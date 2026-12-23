from odoo import fields, models


class StaleCrmStageCleanupLog(models.Model):
    _name = "ninassofts.stale.crm.stage.cleanup.log"
    _description = "Stale CRM Stage Cleanup Log"
    _order = "create_date desc, id desc"

    stage_name = fields.Char(string="Stage Name", required=True, readonly=True)
    stage_id_snapshot = fields.Integer(string="Stage ID", readonly=True)
    action = fields.Selection(
        [
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
