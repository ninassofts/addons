from odoo import fields, models


class StalePartnerTagCleanupLog(models.Model):
    _name = "ninassofts.stale.partner.tag.cleanup.log"
    _description = "Stale Partner Tag Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "tag_name"

    run_at = fields.Datetime(
        string="Run At",
        default=fields.Datetime.now,
        required=True,
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
        ondelete="restrict",
    )
    tag_name = fields.Char(string="Tag Name", readonly=True)
    tag_id_original = fields.Integer(string="Original Tag ID", readonly=True)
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
    note = fields.Text(string="Note", readonly=True)
