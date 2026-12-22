from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    session_guard_enabled = fields.Boolean(
        string="Enable Session Guard",
        config_parameter="ninassofts_session_guard.enabled",
        help="Kill-switch. When disabled, no automatic session timeout is enforced.",
    )
    session_guard_timeout_minutes = fields.Integer(
        string="Global Inactivity Timeout (minutes)",
        config_parameter="ninassofts_session_guard.timeout_minutes",
        default=0,
        help="Global inactivity timeout in minutes. 0 disables automatic timeout. "
        "Users without a personal override use this value.",
    )
    session_guard_last_seen_throttle_minutes = fields.Integer(
        string="Last Seen Throttle (minutes)",
        config_parameter="ninassofts_session_guard.last_seen_throttle_minutes",
        default=5,
        help="Minimum interval before considering last-activity updates. "
        "Used to limit write frequency (performance).",
    )
    session_guard_log_retention_days = fields.Integer(
        string="Log Retention (days)",
        config_parameter="ninassofts_session_guard.log_retention_days",
        default=180,
        help="Number of days to keep audit logs. 0 keeps logs indefinitely.",
    )

    @api.constrains(
        "session_guard_timeout_minutes",
        "session_guard_last_seen_throttle_minutes",
        "session_guard_log_retention_days",
    )
    def _check_session_guard_settings(self):
        for rec in self:
            if rec.session_guard_timeout_minutes < 0:
                raise ValidationError(_("Global inactivity timeout cannot be negative."))
            if rec.session_guard_last_seen_throttle_minutes < 1:
                raise ValidationError(_("Last seen throttle must be at least 1 minute."))
            if rec.session_guard_log_retention_days < 0:
                raise ValidationError(_("Log retention days cannot be negative."))
