import logging
from datetime import timedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError
from odoo.http import request

from .session_guard_log import _session_guard_hash_session_ref

_logger = logging.getLogger(__name__)


class SessionGuardSession(models.Model):
    _name = "ninassofts.session.guard.session"
    _description = "Session Guard Tracked Session"
    _order = "last_activity desc, id desc"
    _rec_name = "display_name"

    display_name = fields.Char(compute="_compute_display_name")
    user_id = fields.Many2one(
        "res.users",
        string="User",
        required=True,
        index=True,
        ondelete="cascade",
        readonly=True,
    )
    session_ref = fields.Char(
        string="Session Reference",
        required=True,
        index=True,
        readonly=True,
        help="Non-sensitive hashed/truncated session reference. Never the raw SID.",
    )
    last_activity = fields.Datetime(string="Last Activity", index=True, readonly=True)
    ip_address = fields.Char(string="IP Address", readonly=True)
    user_agent = fields.Char(string="Device / User Agent", readonly=True)
    revoked = fields.Boolean(string="Revoked", default=False, index=True, readonly=True)
    revoked_at = fields.Datetime(string="Revoked At", readonly=True)
    revoke_reason = fields.Selection(
        [
            ("idle_timeout", "Idle Timeout"),
            ("admin_force", "Admin Force Logout"),
            ("admin_revoke", "Admin Revoke"),
        ],
        string="Revoke Reason",
        readonly=True,
        index=True,
    )
    actor_user_id = fields.Many2one(
        "res.users",
        string="Revoked By",
        readonly=True,
        ondelete="set null",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        index=True,
    )
    is_current = fields.Boolean(string="Current Session", compute="_compute_is_current")

    _sql_constraints = [
        (
            "user_session_ref_uniq",
            "unique(user_id, session_ref)",
            "A session reference must be unique per user.",
        ),
    ]

    @api.depends("session_ref", "user_id")
    def _compute_display_name(self):
        for rec in self:
            user_name = rec.user_id.display_name or _("Unknown")
            ref = rec.session_ref or ""
            rec.display_name = f"{user_name} ({ref})"

    @api.depends("session_ref", "user_id")
    def _compute_is_current(self):
        current_ref = False
        current_uid = False
        try:
            if request and getattr(request, "session", None):
                current_uid = request.session.uid
                current_ref = _session_guard_hash_session_ref(request.session.sid)
        except Exception:
            current_ref = False
            current_uid = False
        for rec in self:
            rec.is_current = bool(
                current_ref and rec.session_ref == current_ref and rec.user_id.id == current_uid
            )

    @api.model
    def _get_current_request_context(self):
        """Return (sid, session_ref, ip, ua) for current HTTP request, or safe defaults."""
        sid = False
        ip_address = False
        user_agent = False
        try:
            if request and getattr(request, "session", None):
                sid = request.session.sid
            if request and getattr(request, "httprequest", None):
                ip_address = request.httprequest.remote_addr
                user_agent = request.httprequest.user_agent.string
        except Exception:
            _logger.debug("Session Guard: could not read current request context", exc_info=True)
        return sid, _session_guard_hash_session_ref(sid), ip_address, (user_agent or "")[:512] or False

    @api.model
    def _register_or_touch_current_session(self, user):
        """Create/update the tracked session row for the current HTTP session.

        Strategy B (Odoo 16): DB-first tracking, no res.device.
        Never stores raw SID. Throttles last_activity writes.
        """
        if not request or not getattr(request, "session", None) or not request.session.sid:
            return self.browse()
        sid, session_ref, ip_address, user_agent = self._get_current_request_context()
        if not session_ref:
            return self.browse()
        now = fields.Datetime.now()
        Session = self.sudo()
        session = Session.search(
            [("user_id", "=", user.id), ("session_ref", "=", session_ref)],
            limit=1,
        )
        vals = {
            "last_activity": now,
            "ip_address": ip_address or False,
            "user_agent": user_agent or False,
        }
        if session:
            if session.revoked:
                return session
            # Throttle last_activity writes to limit DB load.
            throttle = max(int(user._session_guard_get_throttle_minutes() or 5), 1)
            if session.last_activity and (now - session.last_activity).total_seconds() < throttle * 60:
                return session
            session.write(vals)
            return session
        return Session.create(
            {
                "user_id": user.id,
                "session_ref": session_ref,
                "company_id": user.company_id.id if user.company_id else self.env.company.id,
                **vals,
            }
        )

    def _revoke_sessions(self, *, reason, actor_user=None, actor_kind="system", details=False):
        """Mark sessions as revoked and create audit logs.

        DB-first revocation: effective at next request. If the current HTTP session
        is among revoked sessions, caller is responsible for logging out the request.
        """
        if not self:
            return 0
        now = fields.Datetime.now()
        actor = actor_user or self.env["res.users"]
        count = 0
        for session in self.sudo():
            if session.revoked:
                continue
            session.write(
                {
                    "revoked": True,
                    "revoked_at": now,
                    "revoke_reason": reason,
                    "actor_user_id": actor.id if actor else False,
                }
            )
            self.env["ninassofts.session.guard.log"]._log_event(
                target_user=session.user_id,
                actor_user=actor if actor else None,
                actor_kind=actor_kind,
                reason=reason,
                ip_address=session.ip_address,
                user_agent=session.user_agent,
                session_ref=session.session_ref,
                result="done",
                details=details,
            )
            count += 1
        return count

    def action_session_guard_revoke(self):
        """Admin action: revoke selected tracked session(s)."""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can revoke sessions."))
        sessions = self.sudo().browse(self.ids).exists()
        to_revoke = sessions.filtered(lambda s: not s.revoked)
        if to_revoke:
            to_revoke._revoke_sessions(
                reason="admin_revoke",
                actor_user=self.env.user,
                actor_kind="admin",
                details=_("Session revoked by administrator from active sessions list."),
            )
        # If admin revoked their own current session, logout immediately.
        try:
            if request and getattr(request, "session", None) and request.session.sid:
                current_ref = _session_guard_hash_session_ref(request.session.sid)
                current_uid = request.session.uid
                if any(s.user_id.id == current_uid and s.session_ref == current_ref for s in sessions):
                    request.session.logout(keep_db=True)
        except Exception:
            _logger.exception("Session Guard: failed to logout current request after admin revoke")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Session Guard"),
                "message": _("Selected session(s) were revoked. Effect applies at next request."),
                "type": "success",
                "sticky": False,
            },
        }

    @api.model
    def cron_session_guard_expire_inactive(self):
        """Expire idle sessions in batches (Strategy B, DB-first, Odoo 16).

        Does not enumerate session store. Marks DB sessions as revoked; enforcement
        happens on next authenticated request.
        """
        ICP = self.env["ir.config_parameter"].sudo()
        enabled = tools.str2bool(ICP.get_param("ninassofts_session_guard.enabled", "False"))
        if not enabled:
            return 0

        try:
            global_timeout = int(ICP.get_param("ninassofts_session_guard.timeout_minutes", "0") or 0)
        except (TypeError, ValueError):
            global_timeout = 0
        global_timeout = max(global_timeout, 0)

        # Bounded batch of active (non-revoked) sessions, oldest activity first.
        sessions = self.sudo().search(
            [("revoked", "=", False)],
            limit=500,
            order="last_activity asc, id asc",
        )
        if not sessions:
            return 0

        now = fields.Datetime.now()
        to_revoke = self.browse()
        details_by_id = {}
        for session in sessions:
            user = session.user_id
            if not user:
                continue
            effective = user._session_guard_get_effective_timeout_minutes(
                enabled=True, global_timeout=global_timeout
            )
            if effective <= 0:
                continue
            if not session.last_activity:
                continue
            idle_minutes = (now - session.last_activity).total_seconds() / 60.0
            if idle_minutes <= effective:
                continue
            to_revoke |= session
            details_by_id[session.id] = _(
                "Expired by cron after %s minute(s) of inactivity (limit %s).",
                int(idle_minutes),
                effective,
            )

        revoked_count = 0
        for session in to_revoke:
            revoked_count += session._revoke_sessions(
                reason="idle_timeout",
                actor_user=self.env["res.users"],
                actor_kind="cron",
                details=details_by_id.get(session.id),
            )
        if revoked_count:
            _logger.info("Session Guard cron revoked %s idle session(s)", revoked_count)
        return revoked_count
