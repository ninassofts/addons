import logging

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)


class ResDevice(models.Model):
    _inherit = "res.device"

    session_guard_status = fields.Selection(
        [
            ("active", "Active"),
            ("revoked", "Revoked"),
        ],
        string="Status",
        compute="_compute_session_guard_status",
        search="_search_session_guard_status",
    )

    @api.depends("revoked")
    def _compute_session_guard_status(self):
        for device in self:
            device.session_guard_status = "revoked" if device.revoked else "active"

    def _search_session_guard_status(self, operator, value):
        if operator not in ("=", "!="):
            return []
        is_revoked = value == "revoked"
        if operator == "!=":
            is_revoked = not is_revoked
        return [("revoked", "=", is_revoked)]

    def action_session_guard_revoke(self):
        """Admin action: revoke selected device/session (Strategy A, P1).

        Odoo 20.0 (best-effort): Strategy A still targets native res.device/res.device.log.
        TODO (20.0, CRITICAL): Odoo 20.0 introduces ResSession (new class detected in
        res_device.py). Verify whether revocation must also revoke/invalidate ResSession
        records linked to this device/session, and whether res.device._revoke() already
        cascades to ResSession in 20.0. If not, extend this method to revoke ResSession
        safely (without storing raw SID) after runtime confirmation.
        """
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can revoke sessions."))

        devices = self.sudo().browse(self.ids).exists()
        if not devices:
            return False

        for device in devices:
            self.env["ninassofts.session.guard.log"]._log_event(
                target_user=device.user_id,
                actor_user=self.env.user,
                actor_kind="admin",
                reason="admin_revoke",
                ip_address=device.ip_address,
                user_agent=device.browser or device.platform or device.device_type,
                session_identifier=device.session_identifier,
                result="done",
                details=_("Session/device revoked by administrator from active sessions list."),
            )

        # Native revoke handles session store deletion, revoked flag, and logout if current.
        # TODO verify 20.0: confirm res.device._revoke() behavior on Odoo 20.0 (signature,
        # side effects, session store handling) and whether it also invalidates ResSession.
        devices._revoke()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Session Guard"),
                "message": _("Selected session(s) were revoked."),
                "type": "success",
                "sticky": False,
            },
        }

    @api.model
    def cron_session_guard_expire_inactive(self):
        """Expire idle sessions/devices in batches (Strategy A).

        Uses native res.device/res.device.log data. Does not enumerate session store.

        Odoo 20.0 (best-effort): keep Strategy A.
        TODO (20.0, CRITICAL): verify how ResSession participates in session validity
        and whether cron-driven revocation must also target ResSession records.
        TODO (20.0): confirm res.device._revoke() is the correct single revocation point.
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

        # Fetch active devices (view already excludes revoked). Bounded batch.
        devices = self.sudo().search([], limit=500, order="last_activity asc, id asc")
        if not devices:
            return 0

        now = fields.Datetime.now()
        to_revoke = self.env["res.device"].browse()
        for device in devices:
            user = device.user_id
            if not user:
                continue
            user_timeout = int(user.session_guard_timeout_minutes or 0)
            effective = user_timeout if user_timeout > 0 else global_timeout
            if effective <= 0:
                continue
            if not device.last_activity:
                continue
            idle_minutes = (now - device.last_activity).total_seconds() / 60.0
            if idle_minutes <= effective:
                continue

            to_revoke |= device
            self.env["ninassofts.session.guard.log"]._log_event(
                target_user=user,
                actor_user=False,
                actor_kind="cron",
                reason="idle_timeout",
                ip_address=device.ip_address,
                user_agent=device.browser or device.platform or device.device_type,
                session_identifier=device.session_identifier,
                result="done",
                details=_("Expired by cron after %s minute(s) of inactivity (limit %s).", int(idle_minutes), effective),
            )

        if to_revoke:
            # Native revoke removes session files and marks device logs revoked.
            # In cron context there is no current request session; is_current will be false.
            # TODO verify 20.0: confirm res.device._revoke() behavior and ResSession interaction.
            to_revoke._revoke()
            _logger.info("Session Guard cron revoked %s idle device(s)", len(to_revoke))
        return len(to_revoke)
