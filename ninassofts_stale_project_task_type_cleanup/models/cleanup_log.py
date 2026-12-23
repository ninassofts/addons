from odoo import fields, models


class StaleProjectTaskTypeCleanupLog(models.Model):
    _name = "ninassofts.stale.project.task.type.cleanup.log"
    _description = "Stale Project Task Stage Cleanup Log"
    _order = "create_date desc, id desc"

    stage_id = fields.Many2one(
        "project.task.type",
        string="Stage",
        ondelete="set null",
        index=True,
    )
    stage_name = fields.Char(string="Stage Name", required=True)
    action = fields.Selection(
        [
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        index=True,
    )
    details = fields.Text(string="Details")
    reference_count = fields.Integer(string="Reference Count")
    project_count = fields.Integer(string="Project Count")
    user_id = fields.Many2one(
        "res.users",
        string="Run By",
        default=lambda self: self.env.user,
        required=True,
        ondelete="restrict",
    )
