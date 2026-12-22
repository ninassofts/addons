from odoo import fields, models


class StaleAnalyticAccountCleanupLog(models.Model):
    _name = "ninassofts.stale.analytic.account.cleanup.log"
    _description = "Stale Analytic Account Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(
        string="Name",
        required=True,
        default=lambda self: fields.Datetime.now().strftime("Cleanup %Y-%m-%d %H:%M:%S"),
        readonly=True,
    )
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Run By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
        ondelete="restrict",
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    include_never_used = fields.Boolean(string="Include Never Used", readonly=True)
    total_candidates = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Recheck)", readonly=True)
    detail = fields.Text(string="Details", readonly=True)
