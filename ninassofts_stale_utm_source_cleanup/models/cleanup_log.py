from odoo import api, fields, models


class StaleUtmSourceCleanupLog(models.Model):
    _name = "ninassofts.stale.utm.source.cleanup.log"
    _description = "Stale UTM Source Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default="UTM Source Cleanup",
        readonly=True,
    )
    executed_by_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    action_type = fields.Selection(
        [
            ("dry_run", "Dry Run"),
            ("cleanup", "Cleanup"),
            ("cron", "Cron"),
        ],
        string="Action Type",
        required=True,
        default="dry_run",
        readonly=True,
    )
    total_candidates = fields.Integer(string="Candidates", readonly=True)
    cleaned_count = fields.Integer(string="Cleaned", readonly=True)
    skipped_count = fields.Integer(string="Skipped", readonly=True)
    details = fields.Text(string="Details", readonly=True)

    @api.model
    def _cron_cleanup_stale_utm_sources(self):
        """Delegate to the wizard service (cron disabled by default)."""
        return self.env["ninassofts.stale.utm.source.cleanup.wizard"]._cron_cleanup_stale_utm_sources()
