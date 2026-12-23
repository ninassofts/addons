# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StaleAnalyticPlanCleanupLog(models.Model):
    _name = "ninassofts.stale.analytic.plan.cleanup.log"
    _description = "Stale Analytic Plan Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "plan_name"

    plan_name = fields.Char(string="Plan Name", required=True, readonly=True)
    plan_id_snapshot = fields.Integer(string="Plan ID (Snapshot)", readonly=True)
    action = fields.Selection(
        selection=[
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    reference_count = fields.Integer(string="Reference Count", readonly=True)
    reference_summary = fields.Text(string="Reference Summary", readonly=True)
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Performed By",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="set null",
    )

    @api.model
    def cron_cleanup_stale_analytic_plans(self):
        """Cron entry point (disabled by default). Delegates to wizard service logic."""
        self.env["ninassofts.stale.analytic.plan.cleanup.wizard"]._cron_cleanup()
        return True

