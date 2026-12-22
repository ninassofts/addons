from odoo import fields, models


class StaleCrmLostReasonCleanupLog(models.Model):
    _name = "ninassofts.stale.crm.lost.reason.cleanup.log"
    _description = "Stale CRM Lost Reason Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Summary", required=True, readonly=True)
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Run By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    reason_id = fields.Many2one(
        comodel_name="crm.lost.reason",
        string="Lost Reason",
        readonly=True,
        ondelete="set null",
    )
    reason_name = fields.Char(string="Lost Reason Name", readonly=True)
    action_taken = fields.Selection(
        selection=[
            ("archive", "Archived"),
            ("unlink", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    details = fields.Text(string="Details", readonly=True)
