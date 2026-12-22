# -*- coding: utf-8 -*-
# Best-effort port to Odoo 20.0 from 18.0.
# TODO(20.0): Validate cron API/field names on ir.cron and mail.activity domain behavior on Odoo 20.
import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class OverdueActivityCleanupLog(models.Model):
    _name = "ninassofts.overdue.activity.cleanup.log"
    _description = "Overdue Activity Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "display_label"

    display_label = fields.Char(
        string="Label",
        compute="_compute_display_label",
        store=True,
    )
    mode = fields.Selection(
        selection=[
            ("manual", "Manual"),
            ("cron", "Cron"),
        ],
        string="Mode",
        required=True,
        default="manual",
        readonly=True,
        index=True,
    )
    action_type = fields.Selection(
        selection=[
            ("preview", "Preview"),
            ("export", "Export CSV"),
            ("done", "Mark as Done"),
            ("cancel", "Cancel Activities"),
        ],
        string="Action",
        required=True,
        readonly=True,
        index=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    domain_summary = fields.Text(string="Domain / Filters Summary", readonly=True)
    candidate_count = fields.Integer(string="Candidate Count", readonly=True)
    processed_count = fields.Integer(string="Processed Count", readonly=True)
    notes = fields.Text(string="Notes", readonly=True)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
        index=True,
    )

    def _compute_display_label(self):
        for record in self:
            action = dict(record._fields["action_type"].selection).get(record.action_type, "")
            date_part = fields.Datetime.to_string(record.create_date) if record.create_date else ""
            record.display_label = "%s - %s" % (action or "Cleanup", date_part)

    @api.model
    def _cron_overdue_activity_cleanup(self):
        """Safe cron entry point.

        Disabled by default (cron record is inactive). Even when activated, this
        method only performs a dry-run preview count unless an explicit config
        parameter enables automatic action. Automatic destructive actions are not
        enabled in V1.
        """
        icp = self.env["ir.config_parameter"].sudo()
        cron_enabled = icp.get_param("ninassofts_overdue_activity_cleanup.cron_enabled", "False")
        if str(cron_enabled).lower() not in ("1", "true", "yes"):
            _logger.info("Overdue Activity Cleanup cron skipped: cron_enabled is disabled.")
            return

        threshold_raw = icp.get_param("ninassofts_overdue_activity_cleanup.threshold_days", "90")
        try:
            threshold_days = max(0, int(threshold_raw))
        except (TypeError, ValueError):
            threshold_days = 90

        today = fields.Date.context_today(self)
        cutoff = fields.Date.subtract(today, days=threshold_days)
        domain = [("date_deadline", "<", cutoff)]
        candidate_count = self.env["mail.activity"].search_count(domain)
        self.sudo().create(
            {
                "mode": "cron",
                "action_type": "preview",
                "threshold_days": threshold_days,
                "domain_summary": _("Cron dry-run | cutoff before %s | all models | all assignees") % cutoff,
                "candidate_count": candidate_count,
                "processed_count": 0,
                "notes": _("Cron executed in dry-run mode. No activities were modified."),
                "user_id": self.env.user.id,
            }
        )
        _logger.info(
            "Overdue Activity Cleanup cron dry-run: %s candidate(s) older than %s day(s).",
            candidate_count,
            threshold_days,
        )
