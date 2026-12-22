# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StaleFiscalPositionCleanupLog(models.Model):
    _name = "ninassofts.stale.fiscal.position.cleanup.log"
    _description = "Stale Fiscal Position Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default="Stale Fiscal Position Cleanup",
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
    include_never_used = fields.Boolean(string="Include Never Used", readonly=True)
    include_shared_positions = fields.Boolean(
        string="Include Shared Positions",
        readonly=True,
    )
    positions_found = fields.Integer(string="Positions Found", readonly=True)
    positions_archived = fields.Integer(string="Positions Archived", readonly=True)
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
    def _get_last_posted_move_date(self, fiscal_position):
        """Return the most recent posted move date using this fiscal position, or False.

        Uses posted account.move only. Prefers invoice_date, falls back to date.
        """
        move = self.env["account.move"].search(
            [
                ("fiscal_position_id", "=", fiscal_position.id),
                ("state", "=", "posted"),
            ],
            order="invoice_date desc, date desc, id desc",
            limit=1,
        )
        if not move:
            return False
        return move.invoice_date or move.date or False

    @api.model
    def cron_stale_fiscal_position_cleanup_preview(self):
        """Safe cron: preview stale fiscal positions and log counts only. No archive."""
        threshold_days = 365
        cutoff = fields.Date.subtract(fields.Date.context_today(self), days=threshold_days)
        positions = self.env["account.fiscal.position"].search([("active", "=", True)])
        stale_positions = self.env["account.fiscal.position"].browse()
        for position in positions:
            last_used = self._get_last_posted_move_date(position)
            if not last_used or last_used < cutoff:
                stale_positions |= position
        detail_lines = [
            "Cron dry-run preview (no archive performed).",
            "Threshold days: %s" % threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(cutoff),
            "Active fiscal positions scanned: %s" % len(positions),
            "Stale/never-used fiscal positions found: %s" % len(stale_positions),
        ]
        for position in stale_positions[:50]:
            last_used = self._get_last_posted_move_date(position)
            detail_lines.append(
                "- [%s] %s (company=%s, last_used=%s)"
                % (
                    position.id,
                    position.display_name,
                    position.company_id.display_name if position.company_id else "Shared",
                    fields.Date.to_string(last_used) if last_used else "never",
                )
            )
        if len(stale_positions) > 50:
            detail_lines.append("... (%s more)" % (len(stale_positions) - 50))
        self.create(
            {
                "name": "Stale Fiscal Position Cleanup (Cron)",
                "action_type": "cron_preview",
                "threshold_days": threshold_days,
                "include_never_used": True,
                "include_shared_positions": True,
                "positions_found": len(stale_positions),
                "positions_archived": 0,
                "detail": "\n".join(detail_lines),
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )
        return True
