from odoo import fields, models


class StaleIncotermCleanupLog(models.Model):
    _name = "ninassofts.stale.incoterm.cleanup.log"
    _description = "Stale Incoterm Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "action"

    action = fields.Selection(
        selection=[
            ("scan", "Scan"),
            ("archive", "Archive"),
            ("unlink", "Unlink"),
            ("skip", "Skip"),
            ("error", "Error"),
        ],
        required=True,
        index=True,
    )
    incoterm_name = fields.Char(string="Incoterm Name")
    incoterm_code = fields.Char(string="Incoterm Code")
    incoterm_id_display = fields.Integer(string="Incoterm ID", index=True)
    message = fields.Text(string="Message")
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    run_id = fields.Char(string="Run ID", index=True)
