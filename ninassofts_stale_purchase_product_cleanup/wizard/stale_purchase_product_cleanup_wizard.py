# -*- coding: utf-8 -*-
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# TODO 20.0 (best-effort port from 18.0):
# - Validate action reopening pattern (`read()[0]` vs `_for_xml_id`) on Odoo 20 runtime.
# - Validate purchase.order fields/state names (`date_approve`, `date_order`, state in purchase/done).
# - Validate product.template archive API (`action_archive`) and category child_of domain behavior.
# - Validate groups_id behavior on ir.actions.act_window/menus under Odoo 20 ACL model.


class StalePurchaseProductCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.purchase.product.cleanup.wizard"
    _description = "Stale Purchase Product Cleanup Wizard"

    threshold_days = fields.Integer(string="Stale After (Days)", default=365, required=True)
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Product Category",
        ondelete="set null",
        help="Limit the scan to this category and its children. Leave empty to scan all categories.",
    )
    include_never_purchased = fields.Boolean(
        string="Include Never Purchased",
        default=True,
        help="When enabled, products with no confirmed purchase history are included as candidates.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.purchase.product.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Candidates",
    )
    candidate_count = fields.Integer(string="Candidate Count", compute="_compute_candidate_count")
    preview_done = fields.Boolean(string="Preview Done", default=False)
    log_id = fields.Many2one(
        comodel_name="ninassofts.stale.purchase.product.cleanup.log",
        string="Log",
        readonly=True,
        ondelete="set null",
    )

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 0:
                raise UserError(_("The stale threshold must be zero or a positive number of days."))

    def _get_cutoff_date(self):
        self.ensure_one()
        return fields.Date.subtract(fields.Date.context_today(self), days=self.threshold_days)

    def _get_candidate_domain(self):
        self.ensure_one()
        domain = [("active", "=", True), ("purchase_ok", "=", True)]
        if self.categ_id:
            domain.append(("categ_id", "child_of", self.categ_id.id))
        return domain

    def _get_last_purchase_map(self, templates):
        """Return {template_id: (last_date, order_name)} for confirmed purchases.

        Confirmed purchases are purchase orders in states ('purchase', 'done').
        We use order.date_approve when available, otherwise order.date_order.
        The lookup is defensive: it relies on product_id.product_tmpl_id which is
        standard on purchase.order.line across Odoo versions.
        """
        last_map = {}
        if not templates:
            return last_map

        lines = self.env["purchase.order.line"].sudo().search(
            [
                ("order_id.state", "in", ("purchase", "done")),
                ("product_id", "!=", False),
                ("product_id.product_tmpl_id", "in", templates.ids),
            ]
        )
        for line in lines:
            template = line.product_id.product_tmpl_id
            if not template:
                continue
            order = line.order_id
            order_date = order.date_approve or order.date_order
            if not order_date:
                continue
            last_date = fields.Date.to_date(order_date)
            current = last_map.get(template.id)
            if not current or last_date > current[0]:
                last_map[template.id] = (last_date, order.name or "")
        return last_map

    def _is_candidate(self, template, cutoff_date, last_purchase_map):
        """Return (is_candidate, reason, last_date, last_order)."""
        last_info = last_purchase_map.get(template.id)
        if not last_info:
            if self.include_never_purchased:
                return True, _("Never purchased (confirmed)"), False, ""
            return False, "", False, ""
        last_date, last_order = last_info
        if last_date < cutoff_date:
            reason = _("No confirmed purchase since %s") % fields.Date.to_string(last_date)
            return True, reason, last_date, last_order
        return False, "", last_date, last_order

    def _build_candidate_line_vals(self, template, reason, last_date, last_order):
        return {
            "selected": True,
            "product_tmpl_id": template.id,
            "default_code": template.default_code or "",
            "categ_id": template.categ_id.id if template.categ_id else False,
            "last_purchase_date": last_date or False,
            "last_purchase_order": last_order or "",
            "reason": reason,
        }

    def _prepare_log_vals(self, candidate_count, archived_count=0, status="preview", note=""):
        self.ensure_one()
        return {
            "name": _("Stale Purchase Cleanup"),
            "user_id": self.env.user.id,
            "run_date": fields.Datetime.now(),
            "threshold_days": self.threshold_days,
            "cutoff_date": self._get_cutoff_date(),
            "categ_id": self.categ_id.id if self.categ_id else False,
            "include_never_purchased": self.include_never_purchased,
            "candidate_count": candidate_count,
            "archived_count": archived_count,
            "status": status,
            "note": note,
            "company_id": self.env.company.id,
        }

    def action_preview(self):
        self.ensure_one()
        self._check_threshold_days()
        # Access control: only inventory/purchase administrators (settings) should use this tool.
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only administrators can run the stale purchase product cleanup."))

        cutoff_date = self._get_cutoff_date()
        templates = self.env["product.template"].search(self._get_candidate_domain())
        last_purchase_map = self._get_last_purchase_map(templates)

        candidate_vals = []
        for template in templates:
            is_candidate, reason, last_date, last_order = self._is_candidate(
                template, cutoff_date, last_purchase_map
            )
            if is_candidate:
                candidate_vals.append(
                    fields.Command.create(self._build_candidate_line_vals(template, reason, last_date, last_order))
                )

        self.line_ids = [fields.Command.clear()] + candidate_vals
        self.preview_done = True

        note = _(
            "Preview computed on %s products (cutoff: %s, include never purchased: %s)."
        ) % (len(templates), fields.Date.to_string(cutoff_date), _("yes") if self.include_never_purchased else _("no"))
        log_vals = self._prepare_log_vals(
            candidate_count=len(candidate_vals),
            archived_count=0,
            status="preview",
            note=note,
        )
        if self.log_id:
            self.log_id.write(log_vals)
        else:
            self.log_id = self.env["ninassofts.stale.purchase.product.cleanup.log"].create(log_vals)

        return self._reopen_action()

    def _reopen_action(self):
        self.ensure_one()
        action = self.env.ref(
            "ninassofts_stale_purchase_product_cleanup.action_stale_purchase_product_cleanup_wizard"
        ).read()[0]
        action["res_id"] = self.id
        action["target"] = "new"
        return action

    def _get_selected_lines(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("Please select at least one product to archive."))
        return selected

    def action_archive_selected(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only administrators can archive products with this cleanup tool."))
        if not self.preview_done:
            raise UserError(_("Please run Preview before archiving products."))

        selected_lines = self._get_selected_lines()
        templates = selected_lines.mapped("product_tmpl_id").exists()
        if not templates:
            raise UserError(_("The selected products no longer exist. Please refresh the preview."))

        # Server-side recheck at archive time to avoid archiving products that became active/purchased recently.
        cutoff_date = self._get_cutoff_date()
        last_purchase_map = self._get_last_purchase_map(templates)

        to_archive = self.env["product.template"]
        skipped = []
        for line in selected_lines:
            template = line.product_tmpl_id.exists()
            if not template:
                continue
            if not template.active:
                skipped.append(_("%s (already archived)") % (template.display_name,))
                continue
            if not template.purchase_ok:
                skipped.append(_("%s (purchase disabled)") % (template.display_name,))
                continue
            if self.categ_id and not template.categ_id.search_count(
                [("id", "=", template.categ_id.id), ("id", "child_of", self.categ_id.id)]
            ):
                skipped.append(_("%s (outside selected category)") % (template.display_name,))
                continue

            is_candidate, _reason, _last_date, _last_order = self._is_candidate(
                template, cutoff_date, last_purchase_map
            )
            if not is_candidate:
                skipped.append(_("%s (recent confirmed purchase or no longer stale)") % (template.display_name,))
                continue
            to_archive |= template

        if to_archive:
            # Archive at template level (reversible via active flag).
            to_archive.action_archive()

        archived_names = ", ".join(to_archive.mapped("display_name")[:20])
        note_parts = [
            _("Archived %s product(s) out of %s selected.") % (len(to_archive), len(selected_lines)),
        ]
        if archived_names:
            note_parts.append(_("Archived: %s%s") % (archived_names, "..." if len(to_archive) > 20 else ""))
        if skipped:
            skipped_preview = ", ".join(skipped[:20])
            note_parts.append(_("Skipped: %s%s") % (skipped_preview, "..." if len(skipped) > 20 else ""))

        log_vals = self._prepare_log_vals(
            candidate_count=len(self.line_ids),
            archived_count=len(to_archive),
            status="done",
            note="\n".join(note_parts),
        )
        if self.log_id:
            self.log_id.write(log_vals)
        else:
            self.log_id = self.env["ninassofts.stale.purchase.product.cleanup.log"].create(log_vals)

        # Keep only remaining candidates in the wizard for clarity.
        remaining = self.line_ids.filtered(lambda l: l.product_tmpl_id not in to_archive)
        self.line_ids = [fields.Command.clear()] + [
            fields.Command.create({
                "selected": False,
                "product_tmpl_id": line.product_tmpl_id.id,
                "default_code": line.default_code,
                "categ_id": line.categ_id.id if line.categ_id else False,
                "last_purchase_date": line.last_purchase_date,
                "last_purchase_order": line.last_purchase_order,
                "reason": line.reason,
            }) for line in remaining
        ]

        return self._reopen_action()

    def action_export_csv(self):
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only administrators can export this cleanup preview."))
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            _("Selected"),
            _("Product ID"),
            _("Product"),
            _("Internal Reference"),
            _("Category"),
            _("Last Confirmed Purchase Date"),
            _("Last Confirmed Purchase Order"),
            _("Reason"),
        ])
        for line in self.line_ids:
            template = line.product_tmpl_id
            writer.writerow([
                "yes" if line.selected else "no",
                template.id or "",
                template.display_name or "",
                line.default_code or "",
                line.categ_id.display_name if line.categ_id else "",
                fields.Date.to_string(line.last_purchase_date) if line.last_purchase_date else "",
                line.last_purchase_order or "",
                line.reason or "",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_purchase_product_cleanup_%s.csv" % fields.Date.to_string(fields.Date.context_today(self))
        attachment = self.env["ir.attachment"].create({
            "name": filename,
            "type": "binary",
            "datas": content,
            "res_model": self._name,
            "res_id": self.id,
            "mimetype": "text/csv",
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


class StalePurchaseProductCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.purchase.product.cleanup.wizard.line"
    _description = "Stale Purchase Product Cleanup Wizard Line"
    _order = "last_purchase_date asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.purchase.product.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Archive", default=True)
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    default_code = fields.Char(string="Internal Reference", readonly=True)
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Category",
        readonly=True,
        ondelete="set null",
    )
    last_purchase_date = fields.Date(string="Last Confirmed Purchase", readonly=True)
    last_purchase_order = fields.Char(string="Last Purchase Order", readonly=True)
    reason = fields.Char(string="Reason", readonly=True)
