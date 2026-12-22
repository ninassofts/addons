# -*- coding: utf-8 -*-
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleStockRouteCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.stock.route.cleanup.wizard"
    _description = "Stale Stock Route Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Inactive Since (Days)",
        required=True,
        default=180,
        help=(
            "Routes with write date older than this number of days are considered stale. "
            "The write date is used as the primary activity indicator; create date is used as fallback."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Limit the preview to routes belonging to this company. Leave empty to scan all companies.",
    )
    include_shared_routes = fields.Boolean(
        string="Include Shared Routes (No Company)",
        default=False,
        help=(
            "When a company filter is set, also include routes with no company. "
            "Disabled by default to avoid archiving shared routes by accident."
        ),
    )
    exclude_with_rules = fields.Boolean(
        string="Exclude Routes Used by Rules",
        default=True,
        help="Skip routes that are referenced by stock rules (safer).",
    )
    exclude_with_products = fields.Boolean(
        string="Exclude Routes Applied on Products/Categories/Packagings/Warehouses",
        default=True,
        help=(
            "Skip routes that are linked to products, product categories, packagings, "
            "or warehouses (conservative safety filter)."
        ),
    )
    line_ids = fields.One2many(
        "ninassofts.stale.stock.route.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(string="Preview Count", compute="_compute_preview_count")
    state = fields.Selection(
        selection=[("draft", "Draft"), ("preview", "Preview")],
        default="draft",
        required=True,
    )

    @api.depends("line_ids")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))
            if wizard.threshold_days > 36500:
                raise UserError(_("The threshold is too large. Please use a value up to 36500 days."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.subtract(fields.Datetime.now(), days=self.threshold_days)

    def _get_stale_route_domain(self):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        domain = [
            ("active", "=", True),
            "|",
            ("write_date", "<=", cutoff),
            "&",
            ("write_date", "=", False),
            ("create_date", "<=", cutoff),
        ]
        if self.company_id:
            if self.include_shared_routes:
                domain = [*domain, "|", ("company_id", "=", self.company_id.id), ("company_id", "=", False)]
            else:
                domain.append(("company_id", "=", self.company_id.id))
        return domain

    # TODO Odoo 20.0: verify stock.route field names (rule_ids/product_ids/categ_ids/
    # product_categ_ids/packaging_ids/warehouse_ids) against Odoo 20 source.
    def _is_route_excluded(self, route):
        """Return (excluded_bool, reason). Conservative checks based on user options."""
        self.ensure_one()
        reasons = []
        if self.exclude_with_rules:
            rule_count = len(route.rule_ids)
            if rule_count:
                reasons.append(_("used by %s rule(s)") % rule_count)
        if self.exclude_with_products:
            product_count = len(route.product_ids)
            categ_count = len(route.categ_ids) if "categ_ids" in route._fields else 0
            packaging_count = len(route.packaging_ids) if "packaging_ids" in route._fields else 0
            warehouse_count = len(route.warehouse_ids) if "warehouse_ids" in route._fields else 0
            # Some versions expose product_categ_ids; keep safe fallback.
            if not categ_count and "product_categ_ids" in route._fields:
                categ_count = len(route.product_categ_ids)
            if product_count:
                reasons.append(_("applied on %s product(s)") % product_count)
            if categ_count:
                reasons.append(_("applied on %s category(ies)") % categ_count)
            if packaging_count:
                reasons.append(_("applied on %s packaging(s)") % packaging_count)
            if warehouse_count:
                reasons.append(_("applied on %s warehouse(s)") % warehouse_count)
        return bool(reasons), ", ".join(reasons)

    def _build_preview_lines(self):
        self.ensure_one()
        routes = self.env["stock.route"].search(self._get_stale_route_domain(), order="write_date asc, id asc")
        lines = []
        for route in routes:
            excluded, reason = self._is_route_excluded(route)
            if excluded:
                continue
            rule_count = len(route.rule_ids) if "rule_ids" in route._fields else 0
            product_count = len(route.product_ids) if "product_ids" in route._fields else 0
            lines.append(
                {
                    "route_id": route.id,
                    "route_name": route.name,
                    "company_id": route.company_id.id if route.company_id else False,
                    "route_write_date": route.write_date,
                    "route_create_date": route.create_date,
                    "rule_count": rule_count,
                    "product_count": product_count,
                    "reason": reason or _("Stale by write/create date threshold"),
                    "selected": True,
                }
            )
        return routes, lines

    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()
        _all_candidates, line_vals = self._build_preview_lines()
        self.line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in line_vals]
        self.state = "preview"
        self._create_log(action_type="preview", routes_found=len(line_vals), routes_archived=0, detail=self._preview_detail(line_vals))
        return self._action_reload()

    def _preview_detail(self, line_vals):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        header = [
            "Dry-run preview (no archive performed).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff datetime (UTC): %s" % fields.Datetime.to_string(cutoff),
            "Company filter: %s" % (self.company_id.display_name if self.company_id else "All companies"),
            "Include shared routes: %s" % ("Yes" if self.include_shared_routes else "No"),
            "Exclude routes with rules: %s" % ("Yes" if self.exclude_with_rules else "No"),
            "Exclude routes applied on products/categories/packagings/warehouses: %s" % ("Yes" if self.exclude_with_products else "No"),
            "Candidates found: %s" % len(line_vals),
        ]
        for vals in line_vals[:100]:
            header.append(
                "- [%s] %s (company_id=%s, write=%s, create=%s, rules=%s, products=%s)"
                % (
                    vals["route_id"],
                    vals["route_name"],
                    vals["company_id"] or "shared",
                    vals["route_write_date"] or "",
                    vals["route_create_date"] or "",
                    vals["rule_count"],
                    vals["product_count"],
                )
            )
        if len(line_vals) > 100:
            header.append("... (%s more)" % (len(line_vals) - 100))
        return "\n".join(header)

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators can run stale stock route cleanup."))

    def _recheck_route_is_safe(self, route):
        """Server-side recheck before archiving. Returns (safe_bool, reason)."""
        self.ensure_one()
        if not route.exists():
            return False, _("Route no longer exists.")
        if not route.active:
            return False, _("Route is already archived.")
        cutoff = self._get_cutoff_datetime()
        # Company filter recheck
        if self.company_id:
            if self.include_shared_routes:
                if route.company_id and route.company_id != self.company_id:
                    return False, _("Route company is outside the selected scope.")
            else:
                if route.company_id != self.company_id:
                    return False, _("Route company is outside the selected scope.")
        # Age recheck
        route_dt = route.write_date or route.create_date
        if not route_dt or route_dt > cutoff:
            return False, _("Route was updated recently and is no longer stale.")
        # Usage recheck (conservative)
        excluded, reason = self._is_route_excluded(route)
        if excluded:
            return False, reason
        return True, ""

    def action_archive_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines found. Run Preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.route_id)
        if not selected_lines:
            raise UserError(_("No routes selected for archive."))

        archived = self.env["stock.route"].browse()
        skipped_details = []
        for line in selected_lines:
            route = line.route_id
            safe, reason = self._recheck_route_is_safe(route)
            if not safe:
                skipped_details.append("[%s] %s: %s" % (route.id, route.display_name, reason))
                continue
            # Final conservative write: archive only the active flag.
            route.write({"active": False})
            archived |= route

        detail = [
            "Archive action completed (server-side recheck applied).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff datetime (UTC): %s" % fields.Datetime.to_string(self._get_cutoff_datetime()),
            "Company filter: %s" % (self.company_id.display_name if self.company_id else "All companies"),
            "Selected: %s" % len(selected_lines),
            "Archived: %s" % len(archived),
            "Skipped: %s" % len(skipped_details),
        ]
        if archived:
            detail.append("Archived routes:")
            for route in archived:
                detail.append("- [%s] %s" % (route.id, route.display_name))
        if skipped_details:
            detail.append("Skipped routes:")
            detail.extend("- %s" % msg for msg in skipped_details)

        self._create_log(
            action_type="archive",
            routes_found=len(self.line_ids),
            routes_archived=len(archived),
            detail="\n".join(detail),
        )

        # Refresh preview lines to reflect actual state
        remaining = self.line_ids.filtered(lambda l: l.route_id.active)
        removed = self.line_ids - remaining
        if removed:
            removed.unlink()
        for line in remaining:
            safe, reason = self._recheck_route_is_safe(line.route_id)
            line.selected = bool(safe)
            line.reason = reason or _("Still stale and safe to archive")

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale route cleanup"),
                "message": _(
                    "Archived %(archived)s route(s). Skipped %(skipped)s route(s).",
                    archived=len(archived),
                    skipped=len(skipped_details),
                ),
                "type": "warning" if skipped_details else "success",
                "sticky": bool(skipped_details),
                "next": self._action_reload(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Route ID",
            "Route Name",
            "Company",
            "Write Date",
            "Create Date",
            "Rule Count",
            "Product Count",
            "Selected",
            "Reason",
        ])
        for line in self.line_ids:
            writer.writerow([
                line.route_id.id if line.route_id else "",
                line.route_name or "",
                line.company_id.display_name if line.company_id else "",
                fields.Datetime.to_string(line.route_write_date) if line.route_write_date else "",
                fields.Datetime.to_string(line.route_create_date) if line.route_create_date else "",
                line.rule_count,
                line.product_count,
                "yes" if line.selected else "no",
                line.reason or "",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_stock_routes_preview_%s.csv" % fields.Date.to_string(fields.Date.context_today(self))
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": content,
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "text/csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    def _create_log(self, action_type, routes_found, routes_archived, detail):
        self.ensure_one()
        self.env["ninassofts.stale.stock.route.cleanup.log"].create(
            {
                "name": "Stale Route Cleanup",
                "action_type": action_type,
                "threshold_days": self.threshold_days,
                "company_id": self.company_id.id if self.company_id else False,
                "include_shared_routes": self.include_shared_routes,
                "exclude_with_rules": self.exclude_with_rules,
                "exclude_with_products": self.exclude_with_products,
                "routes_found": routes_found,
                "routes_archived": routes_archived,
                "detail": detail,
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }


class StaleStockRouteCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.stock.route.cleanup.wizard.line"
    _description = "Stale Stock Route Cleanup Wizard Line"
    _order = "route_write_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.stock.route.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    route_id = fields.Many2one(
        "stock.route",
        string="Route",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    route_name = fields.Char(string="Route Name", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
    )
    route_write_date = fields.Datetime(string="Last Updated", readonly=True)
    route_create_date = fields.Datetime(string="Created On", readonly=True)
    rule_count = fields.Integer(string="Rules", readonly=True)
    product_count = fields.Integer(string="Products", readonly=True)
    reason = fields.Char(string="Reason / Status", readonly=True)
    selected = fields.Boolean(string="Archive", default=True)
