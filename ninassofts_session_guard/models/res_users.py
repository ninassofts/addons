import logging

from odoo import _, api, fields, http, models, tools
from odoo.exceptions import AccessError
from odoo.http import request

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = "res.users"

    session_guard_timeout_minutes = fields.Integer(
        string="Session Inactivity Timeout (minutes)",
        groups="base.group_system",
        help="Personal inactivity timeout in minutes. Empty/0 = use the global Session Guard timeout.",
    )
    session_guard_timeout_effective_minutes = fields.Integer(
        string="Effective Session Timeout (minutes)",
        compute="_compute_session_guard_timeout_effective_minutes",
        compute_sudo=True,
        help="Effective timeout applied to this user (personal override or global). 0 means disabled.",
    )

    @api.depends("session_guard_timeout_minutes")
    def _compute_session_guard_timeout_effective_minutes(self):
        global_timeout = self._session_guard_get_global_timeout_minutes()
        enabled = self._session_guard_is_enabled()
        for user in self:
            user.session_guard_timeout_effective_minutes = user._session_guard_get_effective_timeout_minutes(
                enabled=enabled,
                global_timeout=global_timeout,
            )

    @api.model
    def _session_guard_is_enabled(self):
        icp = self.env["ir.config_parameter"].sudo()
        return tools.str2bool(icp.get_param("ninassofts_session_guard.enabled", "False"))

    @api.model
    def _session_guard_get_global_timeout_minutes(self):
        icp = self.env["ir.config_parameter"].sudo()
        try:
            value = int(icp.get_param("ninassofts_session_guard.timeout_minutes", "0") or 0)
        except (TypeError, ValueError):
            value = 0
        return max(value, 0)

    @api.model
    def _session_guard_get_throttle_minutes(self):
        icp = self.env["ir.config_parameter"].sudo()
        try:
            value = int(icp.get_param("ninassofts_session_guard.last_seen_throttle_minutes", "5") or 5)
        except (TypeError, ValueError):
            value = 5
        return max(value, 1)

    def _session_guard_get_effective_timeout_minutes(self, enabled=None, global_timeout=None):
        """Return effective timeout in minutes for this user, or 0 if disabled."""
        self.ensure_one()
        if enabled is None:
            enabled = self._session_guard_is_enabled()
        if not enabled:
            return 0
        if global_timeout is None:
            global_timeout = self._session_guard_get_global_timeout_minutes()
        user_timeout = int(self.session_guard_timeout_minutes or 0)
        effective = user_timeout if user_timeout > 0 else int(global_timeout or 0)
        return max(effective, 0)

    def _session_guard_check_request(self):
        """Check current HTTP session for idle timeout (Strategy A, Odoo 20 best-effort).

        Called from ir.http._authenticate after successful authentication.
        Must be safe: no lockout on unexpected errors (caller handles fail-open
        for non-revocation checks), no raw SID storage.

        TODO verify 20.0 (CRITICAL): confirm that res.device.log is still the right
        source of last_activity in Odoo 20.0 and that session_identifier semantics are
        unchanged. Odoo 20.0 adds ResSession (see res_device.py) — verify whether
        ResSession carries/duplicates activity or revocation state that must be checked.
        """
        self.ensure_one()
        if not request or not getattr(request, "session", None) or not request.session.uid:
            return
        if self._is_public() or self._is_superuser():
            return

        enabled = self._session_guard_is_enabled()
        effective_timeout = self._session_guard_get_effective_timeout_minutes(enabled=enabled)
        if not effective_timeout:
            return

        sid = request.session.sid
        if not sid:
            return
        session_identifier = sid[:42]

        # Strategy A: use native res.device.log records (core updates last_activity).
        # We only read/check here to avoid double-writing; core _update_device tracks activity.
        device_log = self.env["res.device.log"].sudo().search(
            [
                ("user_id", "=", self.id),
                ("session_identifier", "=", session_identifier),
                ("revoked", "=", False),
            ],
            order="last_activity desc, id desc",
            limit=1,
        )
        if not device_log or not device_log.last_activity:
            return

        now = fields.Datetime.now()
        idle_minutes = (now - device_log.last_activity).total_seconds() / 60.0
        if idle_minutes <= effective_timeout:
            return

        # Idle timeout exceeded: revoke current device/session and audit log.
        self._session_guard_revoke_device_logs(
            device_logs=device_log,
            reason="idle_timeout",
            actor_user=self.env["res.users"],
            actor_kind="system",
            details=_("Session expired after %s minute(s) of inactivity.", int(idle_minutes)),
        )

        # Ensure current HTTP session is terminated.
        try:
            request.session.logout(keep_db=True)
        except Exception:
            _logger.exception("Session Guard: failed to logout expired session for user %s", self.id)
        raise http.SessionExpiredException("Session expired due to inactivity.")

    def _session_guard_revoke_device_logs(self, device_logs, *, reason, actor_user, actor_kind, details=False):
        """Revoke device logs using native res.device semantics and create audit logs.

        Never stores raw SID; logs use hashed session reference.

        TODO verify 20.0 (CRITICAL): Odoo 20.0 introduces ResSession. Confirm that
        res.device._revoke() also invalidates the corresponding ResSession record(s).
        If not, this helper must also revoke ResSession (lookup by device/session
        identifier as exposed by 20.0 API) to prevent session reuse.
        """
        if not device_logs:
            return self.env["res.device"]

        # Map to res.device rows (SQL view over res.device.log) when possible so we reuse
        # native _revoke() (session store deletion + revoked flag + logout current).
        devices = self.env["res.device"].sudo().browse(device_logs.ids).exists()
        if not devices:
            # Fallback: mark logs revoked directly (best-effort) without session store deletion.
            # TODO verify 20.0: confirm whether res.device.log rows missing from view should be revoked directly.
            device_logs.sudo().write({"revoked": True})
            return self.env["res.device"]

        for device in devices:
            self.env["ninassofts.session.guard.log"]._log_event(
                target_user=device.user_id,
                actor_user=actor_user,
                actor_kind=actor_kind,
                reason=reason,
                ip_address=device.ip_address,
                user_agent=device.browser or device.platform or device.device_type,
                session_identifier=device.session_identifier,
                result="done",
                details=details,
            )

        # Native revoke removes session store files and marks logs revoked.
        # TODO verify 20.0: confirm res.device._revoke() behavior and ResSession cascade.
        devices._revoke()
        return devices

    def action_session_guard_force_logout(self):
        """Admin action: revoke all active sessions/devices for the target user.

        TODO verify 20.0 (CRITICAL): ensure force-logout also invalidates ResSession
        records for the target user on Odoo 20.0 (either via res.device._revoke()
        cascade or an explicit ResSession revocation step).
        """
        for user in self:
            if not self.env.user.has_group("base.group_system"):
                raise AccessError(_("Only administrators can force logout users."))
            devices = self.env["res.device"].sudo().search([("user_id", "=", user.id)])
            if not devices:
                self.env["ninassofts.session.guard.log"]._log_event(
                    target_user=user,
                    actor_user=self.env.user,
                    actor_kind="admin",
                    reason="admin_force",
                    result="skipped",
                    details=_("No active session/device found to revoke."),
                )
                continue

            for device in devices:
                self.env["ninassofts.session.guard.log"]._log_event(
                    target_user=user,
                    actor_user=self.env.user,
                    actor_kind="admin",
                    reason="admin_force",
                    ip_address=device.ip_address,
                    user_agent=device.browser or device.platform or device.device_type,
                    session_identifier=device.session_identifier,
                    result="done",
                    details=_("Forced logout by administrator."),
                )
            # Revoke all target user's devices (including current if admin targets self).
            # TODO verify 20.0: confirm _revoke() covers ResSession.
            devices._revoke()

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Session Guard"),
                "message": _("Active sessions were revoked for the selected user(s)."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
