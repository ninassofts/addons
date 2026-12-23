from odoo import fields, models


class StaleResourceCalendarCleanupLog(models.Model):
    _name = "ninassofts.stale.resource.calendar.cleanup.log"
    _description = "Stale Resource Calendar Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Summary", required=True, readonly=True)
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Run By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    calendar_id = fields.Many2one(
        "resource.calendar",
        string="Calendar",
        readonly=True,
        ondelete="set null",
    )
    calendar_name = fields.Char(string="Calendar Name", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
    )
    action_taken = fields.Selection(
        [
            ("archive", "Archived"),
            ("unlink", "Deleted"),
            ("skip", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
        default="skip",
    )
    details = fields.Text(string="Details", readonly=True)
