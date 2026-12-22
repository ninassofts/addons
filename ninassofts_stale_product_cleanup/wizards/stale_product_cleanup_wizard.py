# -*- coding: utf-8 -*-

# TODO(20.0): Best-effort port from 18.0. Verify against Odoo 20.0 source:
# - ORM/API signatures, field names, cron/view schema, action_archive behavior.


import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleProductCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.product.cleanup.wizard"
    _description = "Stale Product Cleanup Wizard"

    threshold_days = fields.Integer(
        string="No Sales Since (Days)",
        default=180,
        required=True,
        help="Products with no confirmed sale order line on or after the cutoff date are considered stale.",
    )
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Product Category",
        ondelete="set null",
        help="Optional filter. Child categories are included.",
    )
    include_never_sold = fields.Boolean(
        string="Include Never Sold Products",
        default=True,
        help="If enabled, active saleable products with no confirmed sales at all are included.",
    )
    exclude_if_recent_quotation = fields.Boolean(
        string="Exclude Products With Recent Quotation",
        default=False,
        help="If enabled, products present on recent quotation/sent orders are excluded from the preview.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.product.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidates", compute="_compute_candidate_count")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 0:
                raise UserError(_("The threshold must be zero or a positive number of days."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.subtract(fields.Datetime.now(), days=self.threshold_days)

    def _get_confirmed_sale_states(self):
        # Defensive: "done" may exist depending on configuration/version.
        return ("sale", "done")

    def _get_sale_line_template_ids(self, date_from=None, states=None):
        """Return template IDs from sale.order.line matching criteria.

        sudo() is used read-only to avoid missing sales due to record rules,
        which would wrongly classify a product as stale (safety-first).
        """
        domain = [("order_id.state", "in", tuple(states or self._get_confirmed_sale_states()))]
        if date_from:
            domain.append(("order_id.date_order", ">=", date_from))
        lines = self.env["sale.order.line"].sudo().search(domain)
        tmpl_ids = set(lines.mapped("product_template_id").ids)
        tmpl_ids.update(lines.mapped("product_id.product_tmpl_id").ids)
        tmpl_ids.discard(False)
        return tmpl_ids

    def _get_recent_quotation_template_ids(self, date_from):
        # sudo() read-only: safety-first, avoid missing quotations due to record rules.
        domain = [
            ("order_id.state", "in", ("draft", "sent")),
            ("order_id.date_order", ">=", date_from),
        ]
        lines = self.env["sale.order.line"].sudo().search(domain)
        tmpl_ids = set(lines.mapped("product_template_id").ids)
        tmpl_ids.update(lines.mapped("product_id.product_tmpl_id").ids)
        tmpl_ids.discard(False)
        return tmpl_ids

    def _get_last_sale_info(self, product_tmpl_ids):
        """Return {template_id: {'date': datetime, 'order': name}} for confirmed sales."""
        result = {}
        if not product_tmpl_ids:
            return result
        states = self._get_confirmed_sale_states()
        # Query sale lines for the given templates (both template and variant links).
        # sudo() read-only: safety-first for the same reason as _get_sale_line_template_ids.
        domain = [
            ("order_id.state", "in", states),
            "|",
            ("product_template_id", "in", list(product_tmpl_ids)),
            ("product_id.product_tmpl_id", "in", list(product_tmpl_ids)),
        ]
        lines = self.env["sale.order.line"].sudo().search(domain, order="order_id.date_order desc, id desc")
        for line in lines:
            tmpl = line.product_template_id or line.product_id.product_tmpl_id
            if not tmpl or tmpl.id not in product_tmpl_ids or tmpl.id in result:
                continue
            result[tmpl.id] = {
                "date": line.order_id.date_order,
                "order": line.order_id.name,
            }
            if len(result) == len(product_tmpl_ids):
                break
        return result

    def _get_candidate_templates(self):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        base_domain = [("active", "=", True), ("sale_ok", "=", True)]
        if self.categ_id:
            base_domain.append(("categ_id", "child_of", self.categ_id.id))

        candidates = self.env["product.template"].search(base_domain)
        if not candidates:
            return self.env["product.template"], {}, cutoff

        recent_sold_tmpl_ids = self._get_sale_line_template_ids(date_from=cutoff)
        stale = candidates.filtered(lambda t: t.id not in recent_sold_tmpl_ids)

        if not self.include_never_sold:
            ever_sold_tmpl_ids = self._get_sale_line_template_ids(date_from=False)
            stale = stale.filtered(lambda t: t.id in ever_sold_tmpl_ids)

        if self.exclude_if_recent_quotation:
            recent_quote_tmpl_ids = self._get_recent_quotation_template_ids(date_from=cutoff)
            stale = stale.filtered(lambda t: t.id not in recent_quote_tmpl_ids)

        last_sale_info = self._get_last_sale_info(set(stale.ids))
        return stale, last_sale_info, cutoff

    def _build_reason(self, last_info, cutoff):
        if not last_info:
            return _("Never sold (no confirmed sale order line)")
        last_date = last_info.get("date")
        if last_date:
            return _("Last confirmed sale: %s (before cutoff %s)") % (
                fields.Datetime.to_string(last_date),
                fields.Datetime.to_string(cutoff),
            )
        return _("No recent confirmed sale")

    def action_preview(self):
        self.ensure_one()
        stale_templates, last_sale_info, cutoff = self._get_candidate_templates()
        self.line_ids = [fields.Command.clear()]
        lines_vals = []
        for tmpl in stale_templates.sorted(key=lambda t: (t.categ_id.display_name or "", t.name or "")):
            info = last_sale_info.get(tmpl.id)
            lines_vals.append(fields.Command.create({
                "product_tmpl_id": tmpl.id,
                "last_sale_date": info.get("date") if info else False,
                "last_sale_order": info.get("order") if info else False,
                "reason": self._build_reason(info, cutoff),
                "selected": True,
            }))
        self.line_ids = lines_vals
        self.csv_file = False
        self.csv_filename = False
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _is_still_eligible(self, product_tmpl, cutoff):
        """Server-side recheck before archive."""
        if not product_tmpl.exists() or not product_tmpl.active or not product_tmpl.sale_ok:
            return False, _("Product is no longer active/saleable.")
        if self.categ_id:
            in_category = self.env["product.category"].search_count([
                ("id", "=", product_tmpl.categ_id.id),
                ("id", "child_of", self.categ_id.id),
            ])
            if not in_category:
                return False, _("Product is outside the selected category filter.")

        recent_sold_tmpl_ids = self._get_sale_line_template_ids(date_from=cutoff)
        if product_tmpl.id in recent_sold_tmpl_ids:
            return False, _("Product has a recent confirmed sale.")

        if not self.include_never_sold:
            ever_sold_tmpl_ids = self._get_sale_line_template_ids(date_from=False)
            if product_tmpl.id not in ever_sold_tmpl_ids:
                return False, _("Product was never sold and 'Include Never Sold' is disabled.")

        if self.exclude_if_recent_quotation:
            recent_quote_tmpl_ids = self._get_recent_quotation_template_ids(date_from=cutoff)
            if product_tmpl.id in recent_quote_tmpl_ids:
                return False, _("Product has a recent quotation/sent order.")

        return True, _("Eligible")

    def action_archive_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.product_tmpl_id)
        if not selected_lines:
            raise UserError(_("Please select at least one product to archive."))

        cutoff = self._get_cutoff_datetime()
        log_lines_vals = []
        archived_products = self.env["product.template"]
        skipped = 0

        for line in selected_lines:
            product = line.product_tmpl_id
            eligible, message = self._is_still_eligible(product, cutoff)
            if not eligible:
                skipped += 1
                log_lines_vals.append(fields.Command.create({
                    "product_tmpl_id": product.id,
                    "product_name": product.display_name,
                    "default_code": product.default_code or "",
                    "last_sale_date": line.last_sale_date,
                    "action_taken": "skipped",
                    "note": message,
                }))
                continue

            try:
                # Server-side recheck passed: archive template (reversible).
                product.action_archive()
                archived_products |= product
                log_lines_vals.append(fields.Command.create({
                    "product_tmpl_id": product.id,
                    "product_name": product.display_name,
                    "default_code": product.default_code or "",
                    "last_sale_date": line.last_sale_date,
                    "action_taken": "archived",
                    "note": _("Archived by stale product cleanup wizard."),
                }))
            except Exception as exc:
                skipped += 1
                log_lines_vals.append(fields.Command.create({
                    "product_tmpl_id": product.id if product.exists() else False,
                    "product_name": product.display_name if product.exists() else line.display_name,
                    "default_code": product.default_code if product.exists() else (line.default_code or ""),
                    "last_sale_date": line.last_sale_date,
                    "action_taken": "error",
                    "note": str(exc)[:500],
                }))

        log = self.env["ninassofts.stale.product.cleanup.log"].create({
            "user_id": self.env.user.id,
            "executed_at": fields.Datetime.now(),
            "threshold_days": self.threshold_days,
            "categ_id": self.categ_id.id or False,
            "include_never_sold": self.include_never_sold,
            "exclude_if_recent_quotation": self.exclude_if_recent_quotation,
            "candidate_count": len(self.line_ids),
            "archived_count": len(archived_products),
            "note": _("Archived %s product(s), skipped %s.") % (len(archived_products), skipped),
            "line_ids": log_lines_vals,
        })

        return {
            "type": "ir.actions.act_window",
            "name": _("Cleanup Log"),
            "res_model": "ninassofts.stale.product.cleanup.log",
            "res_id": log.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            _("Selected"),
            _("Product ID"),
            _("Product Name"),
            _("Internal Reference"),
            _("Category"),
            _("Last Confirmed Sale"),
            _("Last Sale Order"),
            _("Reason"),
        ])
        for line in self.line_ids:
            writer.writerow([
                "1" if line.selected else "0",
                line.product_tmpl_id.id or "",
                line.product_tmpl_id.display_name or "",
                line.default_code or "",
                line.product_tmpl_id.categ_id.display_name or "",
                fields.Datetime.to_string(line.last_sale_date) if line.last_sale_date else "",
                line.last_sale_order or "",
                line.reason or "",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_products_preview_%s.csv" % fields.Date.to_string(fields.Date.context_today(self))
        self.write({
            "csv_file": content,
            "csv_filename": filename,
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true" % (
                self._name, self.id
            ),
            "target": "self",
        }


class StaleProductCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.product.cleanup.wizard.line"
    _description = "Stale Product Cleanup Wizard Line"
    _order = "last_sale_date asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.product.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        required=True,
        ondelete="cascade",
        domain=[("active", "=", True)],
    )
    default_code = fields.Char(
        string="Internal Reference",
        related="product_tmpl_id.default_code",
        readonly=True,
    )
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Category",
        related="product_tmpl_id.categ_id",
        readonly=True,
    )
    last_sale_date = fields.Datetime(string="Last Confirmed Sale", readonly=True)
    last_sale_order = fields.Char(string="Last Sale Order", readonly=True)
    reason = fields.Char(string="Reason", readonly=True)
