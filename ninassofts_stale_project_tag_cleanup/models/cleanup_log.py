from odoo import api, fields, models


class NinasSoftsStaleProjectTagCleanupLog(models.Model):
    _name = "ninassofts.stale.project.tag.cleanup.log"
    _description = "Stale Project Tag Cleanup Log"
    _order = "create_date desc, id desc"

    tag_name = fields.Char(string="Tag Name", required=True, readonly=True)
    tag_id_original = fields.Integer(string="Original Tag ID", readonly=True)
    action_taken = fields.Selection(
        [
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
    )
    cleanup_date = fields.Datetime(
        string="Cleanup Date",
        default=fields.Datetime.now,
        readonly=True,
    )

    @api.model
    def _cron_cleanup_stale_project_tags(self):
        """Cron entry point (disabled by default).

        Scans for project tags with no linked tasks/projects and applies the same
        safe cleanup as the wizard. Server-side rechecks are performed before any
        destructive action.
        """
        wizard = self.env["ninassofts.stale.project.tag.cleanup.wizard"].create({})
        wizard.action_scan()
        if wizard.line_ids:
            wizard.line_ids.write({"selected": True})
            wizard._do_cleanup()
        return True
