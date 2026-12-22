import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class NinassoftsStaleCrmTagCleanupLog(models.Model):
    _name = "ninassofts.stale.crm.tag.cleanup.log"
    _description = "Stale CRM Tag Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Summary",
        required=True,
        readonly=True,
        default=lambda self: _("Stale CRM Tag Cleanup"),
    )
    executed_by_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
    )
    mode = fields.Selection(
        [
            ("dry_run", "Dry Run"),
            ("archive", "Archive"),
            ("unlink", "Unlink"),
            ("mixed", "Mixed"),
        ],
        string="Mode",
        required=True,
        readonly=True,
        default="dry_run",
    )
    scanned_count = fields.Integer(string="Scanned Tags", readonly=True)
    candidate_count = fields.Integer(string="Unused Candidates", readonly=True)
    cleaned_count = fields.Integer(string="Cleaned Tags", readonly=True)
    skipped_count = fields.Integer(string="Skipped Tags", readonly=True)
    detail = fields.Text(string="Details", readonly=True)

    @api.model
    def _cron_scan_unused_tags(self):
        """Dry-run scan for unused CRM tags. Safe: no cleanup is performed."""
        Tag = self.env["crm.tag"]
        Lead = self.env["crm.lead"].with_context(active_test=False)

        all_tags = Tag.search([])
        used_tag_ids = set(Lead.search([("tag_ids", "!=", False)]).mapped("tag_ids").ids)
        unused_tags = all_tags.filtered(lambda t: t.id not in used_tag_ids)

        detail_lines = [
            _("Dry-run scan executed by scheduled action."),
            _("Scanned tags: %s", len(all_tags)),
            _("Unused candidates: %s", len(unused_tags)),
        ]
        if unused_tags:
            detail_lines.append(_("Unused tags: %s", ", ".join(unused_tags.mapped("name"))))

        detail = "\n".join(detail_lines)
        log = self.create(
            {
                "name": _("Scheduled Stale CRM Tag Scan"),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": "dry_run",
                "scanned_count": len(all_tags),
                "candidate_count": len(unused_tags),
                "cleaned_count": 0,
                "skipped_count": 0,
                "detail": detail,
            }
        )
        _logger.info(
            "Stale CRM Tag Cleanup cron dry-run: scanned=%s unused=%s log_id=%s",
            len(all_tags),
            len(unused_tags),
            log.id,
        )
        return log
