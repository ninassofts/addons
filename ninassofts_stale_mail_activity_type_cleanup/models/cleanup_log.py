from odoo import fields, models


class StaleMailActivityTypeCleanupLog(models.Model):
    _name = "ninassofts.stale.mail.activity.type.cleanup.log"
    _description = "Stale Mail Activity Type Cleanup Log"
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
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    include_never_used = fields.Boolean(string="Include Never Used", readonly=True)
    category_filter = fields.Char(string="Category Filter", readonly=True)
    res_model_filter = fields.Char(string="Model Filter", readonly=True)
    total_candidates = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    skipped_count = fields.Integer(string="Skipped (Recheck)", readonly=True)
    detail = fields.Text(string="Details", readonly=True)
