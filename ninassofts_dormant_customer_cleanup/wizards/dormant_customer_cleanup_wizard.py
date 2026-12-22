import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class DormantCustomerCleanupWizard(models.TransientModel):
    _name = "ninassofts.dormant.customer.cleanup.wizard"
    _description = "Dormant Customer Cleanup Wizard"

    threshold_days = fields.Integer(
        string="No Confirmed Sales Since (Days)",
        required=True,
        default=365,
        help="Partners with no confirmed sale order on or after the cutoff date are considered dormant.",
    )
    salesperson_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        ondelete="set null",
        help="Optional filter on the partner salesperson (user_id).",
    )
    country_id = fields.Many2one(
        comodel_name="res.country",
        string="Country",
        ondelete="set null",
    )
    exclude_user_partners = fields.Boolean(
        string="Exclude Partners Linked to Users",
        default=True,
        help="When enabled, partners linked to one or more internal users are never archived.",
    )
    exclude_open_quotations = fields.Boolean(
        string="Exclude Partners with Open Quotations",
        default=True,
        help="When enabled, partners with draft/sent quotations are not proposed for archiving.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.dormant.customer.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(
        string="Preview Count",
        compute="_compute_preview_count",
    )
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)

    @api.depends("line_ids")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)

    def _get_cutoff_datetime(self):
        self.ensure_one()
        if self.threshold_days < 1:
            raise UserError(_("Threshold (days) must be at least 1."))
        return fields.Datetime.subtract(fields.Datetime.now(), days=self.threshold_days)

    def _get_candidate_domain(self):
        self.ensure_one()
        domain = [
            ("active", "=", True),
            ("customer_rank", ">", 0),
        ]
        if self.exclude_user_partners:
            domain.append(("user_ids", "=", False))
        if self.salesperson_id:
            domain.append(("user_id", "=", self.salesperson_id.id))
        if self.country_id:
            domain.append(("country_id", "=", self.country_id.id))
        return domain

    def _get_partner_ids_with_recent_confirmed_orders(self, candidate_ids, cutoff):
        """Return candidate partner IDs with a recent confirmed sale order.

        Confirmed states include 'sale' and defensively 'done' for older series.
        Both direct partner orders and orders whose commercial partner is the
        candidate are considered.
        """
        if not candidate_ids:
            return set()
        # sudo(): admin-only wizard needs a complete cross-company/order check;
        # access is enforced by menu/ACL (base.group_system) and server-side rechecks.
        SaleOrder = self.env["sale.order"].sudo()
        confirmed_states = ["sale", "done"]
        base_domain = [
            ("state", "in", confirmed_states),
            ("date_order", ">=", cutoff),
        ]
        recent_ids = set()
        direct_orders = SaleOrder.search(base_domain + [("partner_id", "in", list(candidate_ids))])
        recent_ids.update(direct_orders.mapped("partner_id").ids)
        commercial_orders = SaleOrder.search(
            base_domain + [("partner_id.commercial_partner_id", "in", list(candidate_ids))]
        )
        recent_ids.update(commercial_orders.mapped("partner_id.commercial_partner_id").ids)
        return recent_ids & set(candidate_ids)

    def _get_partner_ids_with_open_quotations(self, candidate_ids):
        """Return candidate partner IDs that have draft/sent quotations."""
        if not candidate_ids:
            return set()
        # sudo(): admin-only wizard needs complete order visibility for safety checks.
        SaleOrder = self.env["sale.order"].sudo()
        open_states = ["draft", "sent"]
        open_ids = set()
        direct = SaleOrder.search([("state", "in", open_states), ("partner_id", "in", list(candidate_ids))])
        open_ids.update(direct.mapped("partner_id").ids)
        commercial = SaleOrder.search(
            [
                ("state", "in", open_states),
                ("partner_id.commercial_partner_id", "in", list(candidate_ids)),
            ]
        )
        open_ids.update(commercial.mapped("partner_id.commercial_partner_id").ids)
        return open_ids & set(candidate_ids)

    def _get_last_confirmed_order_date(self, partner_ids):
        if not partner_ids:
            return {}
        # sudo(): read-only lookup for preview display; access controlled by admin-only ACL/menu.
        SaleOrder = self.env["sale.order"].sudo()
        orders = SaleOrder.search(
            [
                ("state", "in", ["sale", "done"]),
                "|",
                ("partner_id", "in", list(partner_ids)),
                ("partner_id.commercial_partner_id", "in", list(partner_ids)),
            ],
            order="date_order desc, id desc",
        )
        last_by_partner = {}
        partner_id_set = set(partner_ids)
        for order in orders:
            for candidate_id in (order.partner_id.id, order.partner_id.commercial_partner_id.id):
                if candidate_id in partner_id_set and candidate_id not in last_by_partner:
                    last_by_partner[candidate_id] = order.date_order
            if len(last_by_partner) == len(partner_id_set):
                break
        return last_by_partner

    def _get_open_quotation_count(self, partner_ids):
        if not partner_ids:
            return {}
        # sudo(): read-only lookup for preview display; access controlled by admin-only ACL/menu.
        SaleOrder = self.env["sale.order"].sudo()
        orders = SaleOrder.search(
            [
                ("state", "in", ["draft", "sent"]),
                "|",
                ("partner_id", "in", list(partner_ids)),
                ("partner_id.commercial_partner_id", "in", list(partner_ids)),
            ]
        )
        counts = {pid: 0 for pid in partner_ids}
        partner_id_set = set(partner_ids)
        for order in orders:
            counted = set()
            for candidate_id in (order.partner_id.id, order.partner_id.commercial_partner_id.id):
                if candidate_id in partner_id_set and candidate_id not in counted:
                    counts[candidate_id] = counts.get(candidate_id, 0) + 1
                    counted.add(candidate_id)
        return counts

    def _find_dormant_partners(self):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        # sudo(): admin-only cleanup evaluates partners across the allowed filter scope;
        # execution is restricted to base.group_system.
        candidates = self.env["res.partner"].sudo().search(self._get_candidate_domain())
        candidate_ids = set(candidates.ids)
        recent_ids = self._get_partner_ids_with_recent_confirmed_orders(candidate_ids, cutoff)
        dormant_ids = candidate_ids - recent_ids
        open_ids = set()
        if self.exclude_open_quotations:
            open_ids = self._get_partner_ids_with_open_quotations(dormant_ids)
            dormant_ids -= open_ids
        # sudo(): browse candidates found by the admin-only preview.
        dormant_partners = self.env["res.partner"].sudo().browse(list(dormant_ids)).exists()
        # Preserve a stable order for UX.
        dormant_partners = dormant_partners.sorted(key=lambda p: ((p.name or "").lower(), p.id))
        return cutoff, candidates, dormant_partners, open_ids

    def action_preview(self):
        self.ensure_one()
        cutoff, _candidates, dormant_partners, _open_ids = self._find_dormant_partners()
        last_dates = self._get_last_confirmed_order_date(dormant_partners.ids)
        open_counts = self._get_open_quotation_count(dormant_partners.ids)

        self.line_ids = [(5, 0, 0)]
        lines = []
        for partner in dormant_partners:
            lines.append(
                (
                    0,
                    0,
                    {
                        "selected": True,
                        "partner_id": partner.id,
                        "partner_email": partner.email,
                        "partner_phone": partner.phone or partner.mobile,
                        "country_id": partner.country_id.id,
                        "salesperson_id": partner.user_id.id,
                        "last_confirmed_order_date": last_dates.get(partner.id),
                        "open_quotation_count": open_counts.get(partner.id, 0),
                    },
                )
            )
        self.write(
            {
                "line_ids": lines,
                "csv_file": False,
                "csv_filename": False,
            }
        )
        return self._action_open_wizard(
            title=_("Dormant Customer Cleanup Preview (%s partners)") % len(dormant_partners)
        )

    def _is_partner_archivable(self, partner, cutoff):
        """Server-side safety check before archiving a partner."""
        self.ensure_one()
        # sudo(): server-side recheck reads full partner/order state before archive.
        partner = partner.sudo().exists()
        if not partner:
            return False, _("Partner no longer exists.")
        if not partner.active:
            return False, _("Partner is already archived.")
        if partner.customer_rank <= 0:
            return False, _("Partner is not marked as a customer.")
        if self.salesperson_id and partner.user_id != self.salesperson_id:
            return False, _("Partner does not match the salesperson filter.")
        if self.country_id and partner.country_id != self.country_id:
            return False, _("Partner does not match the country filter.")
        if self.exclude_user_partners and partner.user_ids:
            return False, _("Partner is linked to one or more users.")
        recent_ids = self._get_partner_ids_with_recent_confirmed_orders({partner.id}, cutoff)
        if partner.id in recent_ids:
            return False, _("Partner has a recent confirmed sale order.")
        if self.exclude_open_quotations:
            open_ids = self._get_partner_ids_with_open_quotations({partner.id})
            if partner.id in open_ids:
                return False, _("Partner has an open quotation.")
        return True, ""

    def action_archive_selected(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No preview lines found. Run the preview first."))
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one partner to archive."))

        cutoff = self._get_cutoff_datetime()
        archived_partners = self.env["res.partner"].browse()
        skipped_messages = []
        for line in selected_lines:
            partner = line.partner_id
            allowed, reason = self._is_partner_archivable(partner, cutoff)
            if not allowed:
                skipped_messages.append(
                    _("%(partner)s: %(reason)s", partner=partner.display_name or line.partner_id.id, reason=reason)
                )
                continue
            partner.write({"active": False})
            archived_partners |= partner

        if not archived_partners and skipped_messages:
            raise UserError(
                _("No partner was archived. Skipped entries:\n%s") % "\n".join(skipped_messages[:20])
            )

        note_parts = []
        if skipped_messages:
            shown = skipped_messages[:20]
            note_parts.append(_("Skipped:"))
            note_parts.extend(shown)
            if len(skipped_messages) > 20:
                note_parts.append(_("- ... and %s more") % (len(skipped_messages) - 20))

        self.env["ninassofts.dormant.customer.cleanup.log"].create(
            {
                "name": fields.Datetime.now().strftime("DCC-%Y%m%d-%H%M%S"),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "threshold_days": self.threshold_days,
                "cutoff_date": cutoff,
                "salesperson_id": self.salesperson_id.id,
                "country_id": self.country_id.id,
                "exclude_user_partners": self.exclude_user_partners,
                "exclude_open_quotations": self.exclude_open_quotations,
                "preview_count": len(self.line_ids),
                "archived_count": len(archived_partners),
                "partner_ids": [(6, 0, archived_partners.ids)],
                "note": "\n".join(note_parts) if note_parts else False,
            }
        )

        # Refresh preview to reflect current database state.
        self.action_preview()
        message = _("%s partner(s) archived.", len(archived_partners))
        if skipped_messages:
            message += " " + _("%s partner(s) skipped by safety checks.", len(skipped_messages))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Dormant Customer Cleanup"),
                "message": message,
                "type": "warning" if skipped_messages else "success",
                "sticky": bool(skipped_messages),
                "next": self._action_open_wizard(title=_("Dormant Customer Cleanup")),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        lines = self.line_ids.filtered("selected") or self.line_ids
        if not lines:
            raise UserError(_("There is no preview line to export. Run the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Partner ID",
                "Partner Name",
                "Email",
                "Phone",
                "Country",
                "Salesperson",
                "Last Confirmed Order Date",
                "Open Quotation Count",
            ]
        )
        for line in lines:
            writer.writerow(
                [
                    line.partner_id.id,
                    line.partner_id.display_name or "",
                    line.partner_email or "",
                    line.partner_phone or "",
                    line.country_id.display_name or "",
                    line.salesperson_id.display_name or "",
                    fields.Datetime.to_string(line.last_confirmed_order_date)
                    if line.last_confirmed_order_date
                    else "",
                    line.open_quotation_count,
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "dormant_customers_preview_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write({"csv_file": content, "csv_filename": filename})
        return self._action_open_wizard(title=_("Dormant Customer Cleanup"))

    def _action_open_wizard(self, title=None):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": title or _("Dormant Customer Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class DormantCustomerCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.dormant.customer.cleanup.wizard.line"
    _description = "Dormant Customer Cleanup Wizard Line"
    _order = "partner_name, id"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.dormant.customer.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Select", default=True)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Partner",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    partner_name = fields.Char(related="partner_id.name", string="Name", store=False, readonly=True)
    partner_email = fields.Char(string="Email", readonly=True)
    partner_phone = fields.Char(string="Phone", readonly=True)
    country_id = fields.Many2one(
        comodel_name="res.country",
        string="Country",
        readonly=True,
        ondelete="set null",
    )
    salesperson_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        readonly=True,
        ondelete="set null",
    )
    last_confirmed_order_date = fields.Datetime(string="Last Confirmed Order", readonly=True)
    open_quotation_count = fields.Integer(string="Open Quotations", readonly=True)
