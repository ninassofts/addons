import base64
import csv
import io
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


CONFIRMED_PO_STATES = ("purchase", "done")
OPEN_RFQ_STATES = ("draft", "sent", "to approve")


class DormantVendorCleanupWizard(models.TransientModel):
    _name = "ninassofts.dormant.vendor.cleanup.wizard"
    _description = "Dormant Vendor Cleanup Wizard"

    threshold_days = fields.Integer(
        string="No Confirmed PO Since (Days)",
        required=True,
        default=365,
        help="Vendors with no confirmed purchase order (RFQ/PO state: Purchase or Done) "
        "within this number of days are considered dormant.",
    )
    country_id = fields.Many2one(
        "res.country",
        string="Country",
        help="Optional filter: only evaluate vendors from this country.",
    )
    exclude_user_partners = fields.Boolean(
        string="Exclude Partners Linked to Users",
        default=True,
        help="When enabled, partners linked to one or more internal/portal users are excluded.",
    )
    exclude_open_rfqs = fields.Boolean(
        string="Exclude If Open RFQ Exists",
        default=True,
        help="When enabled, vendors with an open RFQ (Draft, Sent, or To Approve) are excluded.",
    )
    line_ids = fields.One2many(
        "ninassofts.dormant.vendor.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidate Count", compute="_compute_candidate_count")
    state = fields.Selection(
        [
            ("draft", "Configure"),
            ("preview", "Preview"),
        ],
        default="draft",
        required=True,
    )
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days <= 0:
                raise ValidationError(_("The threshold must be greater than 0 days."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.now() - timedelta(days=self.threshold_days)

    def _get_base_partner_domain(self):
        self.ensure_one()
        domain = [("active", "=", True), ("supplier_rank", ">", 0)]
        if self.country_id:
            domain.append(("country_id", "=", self.country_id.id))
        return domain

    def _get_user_linked_partner_ids(self, partners):
        """Return partner IDs linked to res.users (any user).

        Uses sudo() only to read the user-partner link for the safety check;
        no user data is exposed to non-admins (wizard is admin-only).
        """
        if not partners:
            return set()
        users = self.env["res.users"].sudo().search([("partner_id", "in", partners.ids)])
        return set(users.mapped("partner_id").ids)

    def _get_recent_confirmed_po_partner_ids(self, commercial_partner_ids, cutoff):
        """Commercial partner IDs with a confirmed PO on/after cutoff."""
        if not commercial_partner_ids:
            return set()
        orders = self.env["purchase.order"].search(
            [
                ("state", "in", list(CONFIRMED_PO_STATES)),
                ("date_order", ">=", cutoff),
                ("partner_id.commercial_partner_id", "in", list(commercial_partner_ids)),
            ]
        )
        return set(orders.mapped("partner_id.commercial_partner_id").ids)

    def _get_open_rfq_partner_ids(self, commercial_partner_ids):
        """Commercial partner IDs with an open RFQ."""
        if not commercial_partner_ids:
            return set()
        orders = self.env["purchase.order"].search(
            [
                ("state", "in", list(OPEN_RFQ_STATES)),
                ("partner_id.commercial_partner_id", "in", list(commercial_partner_ids)),
            ]
        )
        return set(orders.mapped("partner_id.commercial_partner_id").ids)

    def _get_last_confirmed_po_dates(self, commercial_partner_ids):
        """Return {commercial_partner_id: last_confirmed_po_datetime}."""
        if not commercial_partner_ids:
            return {}
        # Odoo 16: use read_group (classic signature) for compatibility with 16.0.
        groups = self.env["purchase.order"].read_group(
            domain=[
                ("state", "in", list(CONFIRMED_PO_STATES)),
                ("partner_id.commercial_partner_id", "in", list(commercial_partner_ids)),
            ],
            fields=["date_order:max"],
            groupby=["partner_id.commercial_partner_id"],
            lazy=False,
        )
        result = {}
        for group in groups:
            commercial = group.get("partner_id.commercial_partner_id")
            commercial_id = commercial[0] if commercial else False
            if commercial_id:
                result[commercial_id] = group.get("date_order")
        return result

    def _get_open_rfq_counts(self, commercial_partner_ids):
        """Return {commercial_partner_id: count}."""
        if not commercial_partner_ids:
            return {}
        # Odoo 16: use read_group (classic signature) for compatibility with 16.0.
        groups = self.env["purchase.order"].read_group(
            domain=[
                ("state", "in", list(OPEN_RFQ_STATES)),
                ("partner_id.commercial_partner_id", "in", list(commercial_partner_ids)),
            ],
            fields=["__count"],
            groupby=["partner_id.commercial_partner_id"],
            lazy=False,
        )
        result = {}
        for group in groups:
            commercial = group.get("partner_id.commercial_partner_id")
            commercial_id = commercial[0] if commercial else False
            if commercial_id:
                count = group.get("__count")
                if count is None:
                    count = group.get("partner_id.commercial_partner_id_count", 0)
                result[commercial_id] = count
        return result

    def _find_dormant_partners(self):
        """Return list of dicts describing dormant vendor candidates."""
        self.ensure_one()
        if self.threshold_days <= 0:
            raise ValidationError(_("The threshold must be greater than 0 days."))

        partners = self.env["res.partner"].search(self._get_base_partner_domain())
        if not partners:
            return []

        if self.exclude_user_partners:
            user_linked_ids = self._get_user_linked_partner_ids(partners)
            partners = partners.filtered(lambda p: p.id not in user_linked_ids)
        if not partners:
            return []

        commercial_by_partner = {p.id: p.commercial_partner_id for p in partners}
        commercial_ids = set(partners.mapped("commercial_partner_id").ids)
        cutoff = self._get_cutoff_datetime()

        recent_confirmed_ids = self._get_recent_confirmed_po_partner_ids(commercial_ids, cutoff)
        open_rfq_ids = (
            self._get_open_rfq_partner_ids(commercial_ids) if self.exclude_open_rfqs else set()
        )
        last_po_dates = self._get_last_confirmed_po_dates(commercial_ids)
        open_rfq_counts = self._get_open_rfq_counts(commercial_ids) if self.exclude_open_rfqs else {}

        candidates = []
        for partner in partners.sorted(key=lambda p: (p.name or "").lower()):
            commercial = commercial_by_partner.get(partner.id)
            commercial_id = commercial.id if commercial else False
            if commercial_id in recent_confirmed_ids:
                continue
            if self.exclude_open_rfqs and commercial_id in open_rfq_ids:
                continue
            candidates.append(
                {
                    "partner_id": partner.id,
                    "partner_name": partner.display_name or partner.name or str(partner.id),
                    "commercial_partner_id": commercial_id,
                    "country_id": partner.country_id.id or False,
                    "last_confirmed_po_date": last_po_dates.get(commercial_id),
                    "open_rfq_count": open_rfq_counts.get(commercial_id, 0),
                }
            )
        return candidates

    def action_preview(self):
        self.ensure_one()
        self.line_ids.unlink()
        candidates = self._find_dormant_partners()
        lines = [
            (
                0,
                0,
                {
                    "selected": True,
                    "partner_id": data["partner_id"],
                    "partner_name": data["partner_name"],
                    "commercial_partner_id": data["commercial_partner_id"],
                    "country_id": data["country_id"],
                    "last_confirmed_po_date": data["last_confirmed_po_date"],
                    "open_rfq_count": data["open_rfq_count"],
                },
            )
            for data in candidates
        ]
        self.write({"state": "preview", "line_ids": lines, "export_file": False, "export_filename": False})
        return self._return_action()

    def action_reset(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({"state": "draft", "export_file": False, "export_filename": False})
        return self._return_action()

    def _get_selected_partners(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.partner_id)
        partners = selected_lines.mapped("partner_id").exists()
        if not partners:
            raise UserError(_("Please select at least one vendor to archive."))
        return partners

    def _recheck_partner_is_safe_to_archive(self, partner):
        """Server-side safety recheck before archiving a partner."""
        self.ensure_one()
        if not partner.exists() or not partner.active:
            return False, _("Partner is missing or already archived.")
        if partner.supplier_rank <= 0:
            return False, _("Partner is no longer marked as a vendor (supplier_rank <= 0).")
        if self.country_id and partner.country_id != self.country_id:
            return False, _("Partner country no longer matches the selected filter.")

        if self.exclude_user_partners:
            # sudo() only to check the user-partner link (safety control); admin-only wizard.
            has_user = bool(
                self.env["res.users"].sudo().search_count([("partner_id", "=", partner.id)], limit=1)
            )
            if has_user:
                return False, _("Partner is linked to a user.")

        commercial = partner.commercial_partner_id
        cutoff = self._get_cutoff_datetime()
        recent_confirmed = self.env["purchase.order"].search_count(
            [
                ("state", "in", list(CONFIRMED_PO_STATES)),
                ("date_order", ">=", cutoff),
                ("partner_id.commercial_partner_id", "=", commercial.id),
            ],
            limit=1,
        )
        if recent_confirmed:
            return False, _("Partner has a recent confirmed purchase order.")

        if self.exclude_open_rfqs:
            open_rfq = self.env["purchase.order"].search_count(
                [
                    ("state", "in", list(OPEN_RFQ_STATES)),
                    ("partner_id.commercial_partner_id", "=", commercial.id),
                ],
                limit=1,
            )
            if open_rfq:
                return False, _("Partner has an open RFQ.")

        return True, ""

    def action_archive_selected(self):
        self.ensure_one()
        if self.state != "preview":
            raise UserError(_("Please run the preview before archiving vendors."))
        if self.threshold_days <= 0:
            raise ValidationError(_("The threshold must be greater than 0 days."))

        selected_partners = self._get_selected_partners()
        cutoff = self._get_cutoff_datetime()
        last_po_dates = self._get_last_confirmed_po_dates(
            set(selected_partners.mapped("commercial_partner_id").ids)
        )

        archived_partners = self.env["res.partner"]
        skipped = []
        for partner in selected_partners:
            is_safe, reason = self._recheck_partner_is_safe_to_archive(partner)
            if not is_safe:
                skipped.append(_("%(partner)s: %(reason)s", partner=partner.display_name, reason=reason))
                continue
            # Archive the vendor. write on recordset is fine per partner but we need per-partner log.
            partner.write({"active": False})
            archived_partners |= partner
            self.env["ninassofts.dormant.vendor.cleanup.log"].create(
                {
                    "partner_id": partner.id,
                    "partner_name": partner.display_name or partner.name or str(partner.id),
                    "commercial_partner_id": partner.commercial_partner_id.id,
                    "country_id": partner.country_id.id or False,
                    "last_confirmed_po_date": last_po_dates.get(partner.commercial_partner_id.id),
                    "threshold_days": self.threshold_days,
                    "archived_by_id": self.env.user.id,
                    "archived_date": fields.Datetime.now(),
                    "company_id": self.env.company.id,
                    "note": _("Archived by Dormant Vendor Cleanup wizard (cutoff: %s).")
                    % fields.Datetime.to_string(cutoff),
                }
            )

        # Rebuild preview to reflect current state.
        remaining_candidates = self._find_dormant_partners()
        self.line_ids.unlink()
        self.write(
            {
                "state": "preview",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "selected": True,
                            "partner_id": data["partner_id"],
                            "partner_name": data["partner_name"],
                            "commercial_partner_id": data["commercial_partner_id"],
                            "country_id": data["country_id"],
                            "last_confirmed_po_date": data["last_confirmed_po_date"],
                            "open_rfq_count": data["open_rfq_count"],
                        },
                    )
                    for data in remaining_candidates
                ],
            }
        )

        message = _(
            "Dormant vendor cleanup completed. Archived: %(archived)s. Skipped: %(skipped)s.",
            archived=len(archived_partners),
            skipped=len(skipped),
        )
        if skipped:
            message += "\n" + _("Skipped details:\n- %s") % "\n- ".join(skipped[:20])
            if len(skipped) > 20:
                message += "\n- " + _("%s more...", len(skipped) - 20)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Dormant Vendor Cleanup"),
                "message": message,
                "type": "warning" if skipped else "success",
                "sticky": bool(skipped),
                "next": self._return_action(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview data to export. Run the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Partner ID",
                "Vendor Name",
                "Commercial Partner ID",
                "Country",
                "Last Confirmed PO Date",
                "Open RFQ Count",
                "Selected",
                "Threshold Days",
            ]
        )
        for line in self.line_ids.sorted(key=lambda l: (l.partner_name or "").lower()):
            writer.writerow(
                [
                    line.partner_id.id or "",
                    line.partner_name or "",
                    line.commercial_partner_id.id or "",
                    line.country_id.display_name or "",
                    fields.Datetime.to_string(line.last_confirmed_po_date) if line.last_confirmed_po_date else "",
                    line.open_rfq_count,
                    "yes" if line.selected else "no",
                    self.threshold_days,
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "dormant_vendors_preview_%s.csv" % fields.Date.to_string(fields.Date.context_today(self))
        self.write({"export_file": content, "export_filename": filename})
        return self._return_action()

    def _return_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _cron_archive_dormant_vendors(self, threshold_days=365, country_id=False, exclude_user_partners=True, exclude_open_rfqs=True):
        """Cron-safe entry point (disabled by default).

        Creates a wizard, computes candidates, and archives safe ones.
        Intended for administrators who explicitly enable and configure the cron.
        """
        wizard = self.create(
            {
                "threshold_days": int(threshold_days),
                "country_id": country_id or False,
                "exclude_user_partners": bool(exclude_user_partners),
                "exclude_open_rfqs": bool(exclude_open_rfqs),
                "state": "draft",
            }
        )
        candidates = wizard._find_dormant_partners()
        if not candidates:
            return 0

        archived_count = 0
        cutoff = wizard._get_cutoff_datetime()
        partner_ids = [c["partner_id"] for c in candidates]
        partners = self.env["res.partner"].browse(partner_ids).exists()
        last_po_dates = wizard._get_last_confirmed_po_dates(set(partners.mapped("commercial_partner_id").ids))
        for partner in partners:
            is_safe, _reason = wizard._recheck_partner_is_safe_to_archive(partner)
            if not is_safe:
                continue
            partner.write({"active": False})
            self.env["ninassofts.dormant.vendor.cleanup.log"].create(
                {
                    "partner_id": partner.id,
                    "partner_name": partner.display_name or partner.name or str(partner.id),
                    "commercial_partner_id": partner.commercial_partner_id.id,
                    "country_id": partner.country_id.id or False,
                    "last_confirmed_po_date": last_po_dates.get(partner.commercial_partner_id.id),
                    "threshold_days": wizard.threshold_days,
                    "archived_by_id": self.env.user.id,
                    "archived_date": fields.Datetime.now(),
                    "company_id": self.env.company.id,
                    "note": _("Archived by Dormant Vendor Cleanup scheduled action (cutoff: %s).")
                    % fields.Datetime.to_string(cutoff),
                }
            )
            archived_count += 1
        return archived_count


class DormantVendorCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.dormant.vendor.cleanup.wizard.line"
    _description = "Dormant Vendor Cleanup Wizard Line"
    _order = "partner_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.dormant.vendor.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    partner_name = fields.Char(string="Vendor Name", readonly=True)
    commercial_partner_id = fields.Many2one(
        "res.partner",
        string="Commercial Entity",
        readonly=True,
        ondelete="set null",
    )
    country_id = fields.Many2one("res.country", string="Country", readonly=True)
    last_confirmed_po_date = fields.Datetime(string="Last Confirmed PO", readonly=True)
    open_rfq_count = fields.Integer(string="Open RFQs", readonly=True)
