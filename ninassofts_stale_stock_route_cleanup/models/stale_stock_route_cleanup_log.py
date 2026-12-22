# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StaleStockRouteCleanupLog(models.Model):
    _name = "ninassofts.stale.stock.route.cleanup.log"
    _description = "Stale Stock Route Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default="Stale Route Cleanup",
        readonly=True,
    )
    action_type = fields.Selection(
        selection=[
            ("preview", "Preview"),
            ("archive", "Archive"),
            ("cron_preview", "Cron Preview"),
        ],
        string="Action Type",
        required=True,
        readonly=True,
        index=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company Filter",
        readonly=True,
        ondelete="set null",
    )
    include_shared_routes = fields.Boolean(
        string="Include Shared Routes",
        readonly=True,
    )
    exclude_with_rules = fields.Boolean(string="Excluded Routes With Rules", readonly=True)
    exclude_with_products = fields.Boolean(string="Excluded Routes With Products", readonly=True)
    routes_found = fields.Integer(string="Routes Found", readonly=True)
    routes_archived = fields.Integer(string="Routes Archived", readonly=True)
    detail = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Executed By",
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="set null",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        readonly=True,
        default=fields.Datetime.now,
    )

    @api.depends("name", "action_type", "executed_at")
    def _compute_display_name(self):
        type_labels = dict(self._fields["action_type"].selection)
        for rec in self:
            label = type_labels.get(rec.action_type, "")
            ts = fields.Datetime.to_string(rec.executed_at) if rec.executed_at else ""
            parts = [p for p in [rec.name or "Cleanup", label, ts] if p]
            rec.display_name = " - ".join(parts)

    @api.model
    def cron_stale_stock_route_cleanup_preview(self):
        """Safe cron: preview stale routes and log counts only. No archive."""
        threshold_days = 180
        cutoff = fields.Datetime.subtract(fields.Datetime.now(), days=threshold_days)
        domain = [
            ("active", "=", True),
            "|",
            ("write_date", "<=", cutoff),
            "&",
            ("write_date", "=", False),
            ("create_date", "<=", cutoff),
        ]
        routes = self.env["stock.route"].search(domain)
        detail_lines = [
            "Cron dry-run preview (no archive performed).",
            "Threshold days: %s" % threshold_days,
            "Routes found: %s" % len(routes),
        ]
        for route in routes[:50]:
            detail_lines.append(
                "- [%s] %s (company=%s, write_date=%s, create_date=%s)"
                % (
                    route.id,
                    route.display_name,
                    route.company_id.display_name if route.company_id else "Shared",
                    fields.Datetime.to_string(route.write_date) if route.write_date else "",
                    fields.Datetime.to_string(route.create_date) if route.create_date else "",
                )
            )
        if len(routes) > 50:
            detail_lines.append("... (%s more)" % (len(routes) - 50))
        self.create(
            {
                "name": "Stale Route Cleanup (Cron)",
                "action_type": "cron_preview",
                "threshold_days": threshold_days,
                "routes_found": len(routes),
                "routes_archived": 0,
                "detail": "\n".join(detail_lines),
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )
        return True
