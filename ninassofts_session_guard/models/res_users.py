import logging

from odoo import _, api, fields, http, models, tools
from odoo.exceptions import AccessError
from odoo.http import request

from .session_guard_log import _session_guard_hash_session_ref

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
        """Check current HTTP session for revocation / idle timeout (Strategy B, Odoo 17).

        Called from ir.http._authenticate after successful authentication.
        DB-first, store-agnostic: uses ninassofts.session.guard.session.
        - Registers/touches the current session.
        - If revoked => logout + raise SessionExpiredException.
        - If timeout exceeded => revoke + audit log + logout + raise.
        Never stores raw SID.
        """
        self.ensure_one()
        if not request or not getattr(request, "session", None) or not request.session.uid:
            return
        if self._is_public() or self._is_superuser():
            return

        sid = request.session.sid
        if not sid:
            return
        session_ref = _session_guard_hash_session_ref(sid)
        if not session_ref:
            return

        SessionModel = self.env["ninassofts.session.guard.session"].sudo()
        session_rec = SessionModel._register_or_touch_current_session(self)

        # Admin-forced revocation is enforced even when timeout kill-switch is off.
        if session_rec and session_rec.revoked:
            try:
                request.session.logout(keep_db=True)
            except Exception:
                _logger.exception("Session Guard: failed to logout revoked session for user %s", self.id)
            raise http.SessionExpiredException("Session expired")

        enabled = self._session_guard_is_enabled()
        effective_timeout = self._session_guard_get_effective_timeout_minutes(enabled=enabled)
        if not effective_timeout:
            return
        if not session_rec or not session_rec.last_activity:
            return

        now = fields.Datetime.now()
        idle_minutes = (now - session_rec.last_activity).total_seconds() / 60.0
        if idle_minutes <= effective_timeout:
            return

        # Idle timeout exceeded: revoke current tracked session and audit log.
        session_rec._revoke_sessions(
            reason="idle_timeout",
            actor_user=self.env["res.users"],
            actor_kind="system",
            details=_("Session expired after %s minute(s) of inactivity.", int(idle_minutes)),
        )

        try:
            request.session.logout(keep_db=True)
        except Exception:
            _logger.exception("Session Guard: failed to logout expired session for user %s", self.id)
        raise http.SessionExpiredException("Session expired due to inactivity.")

    def action_session_guard_force_logout(self):
        """Admin action: revoke all active tracked sessions for the target user.

        Strategy B (Odoo 17): DB-first revocation; effect at next request.
        """
        for user in self:
            if not self.env.user.has_group("base.group_system"):
                raise AccessError(_("Only administrators can force logout users."))
            sessions = self.env["ninassofts.session.guard.session"].sudo().search(
                [("user_id", "=", user.id), ("revoked", "=", False)]
            )
            if not sessions:
                self.env["ninassofts.session.guard.log"]._log_event(
                    target_user=user,
                    actor_user=self.env.user,
                    actor_kind="admin",
                    reason="admin_force",
                    result="skipped",
                    details=_("No active session found to revoke."),
                )
                continue

            sessions._revoke_sessions(
                reason="admin_force",
                actor_user=self.env.user,
                actor_kind="admin",
                details=_("Forced logout by administrator."),
            )

            # If admin revoked their own current session, logout immediately.
            try:
                if request and getattr(request, "session", None) and request.session.uid == user.id:
                    request.session.logout(keep_db=True)
            except Exception:
                _logger.exception("Session Guard: failed to logout current request during force logout")

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Session Guard"),
                "message": _("Active sessions were revoked for the selected user(s). Effect applies at next request."),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
