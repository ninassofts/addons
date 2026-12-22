from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSessionGuard(TransactionCase):
    """Odoo 20.0 port (best-effort, Strategy A).

    These tests mirror the 19.0 suite and cover model/config/log logic that is
    expected to remain stable. Runtime validation on a real Odoo 20.0 instance is
    REQUIRED before publishing, especially around:
    - res.device / res.device.log behavior and _revoke() side effects
    - the new ResSession model interaction with revocation
    - ir.http._authenticate hook signature/invocation in 20.0
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.group_user = cls.env.ref("base.group_user")
        cls.user = cls.env["res.users"].create(
            {
                "name": "Session Guard Test User",
                "login": "session_guard_test_user",
                "email": "session_guard_test_user@example.com",
                "groups_id": [(6, 0, [cls.group_user.id])],
            }
        )

    def _set_settings(self, enabled, timeout, retention=180):
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ninassofts_session_guard.enabled", "True" if enabled else "False")
        icp.set_param("ninassofts_session_guard.timeout_minutes", str(timeout))
        icp.set_param("ninassofts_session_guard.log_retention_days", str(retention))

    def test_effective_timeout_uses_global(self):
        self._set_settings(enabled=True, timeout=30)
        self.user.session_guard_timeout_minutes = 0
        self.assertEqual(self.user._session_guard_get_effective_timeout_minutes(), 30)

    def test_effective_timeout_user_override(self):
        self._set_settings(enabled=True, timeout=30)
        self.user.session_guard_timeout_minutes = 5
        self.assertEqual(self.user._session_guard_get_effective_timeout_minutes(), 5)

    def test_disabled_kill_switch(self):
        self._set_settings(enabled=False, timeout=30)
        self.user.session_guard_timeout_minutes = 5
        self.assertEqual(self.user._session_guard_get_effective_timeout_minutes(), 0)

    def test_log_creation_hashes_session_ref(self):
        log = self.env["ninassofts.session.guard.log"]._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="admin",
            reason="admin_force",
            ip_address="127.0.0.1",
            user_agent="TestBrowser",
            session_identifier="secret_sid_1234567890",
            result="done",
            details="test",
        )
        self.assertTrue(log)
        self.assertEqual(log.user_id, self.user)
        self.assertEqual(log.actor_user_id, self.admin)
        self.assertEqual(log.reason, "admin_force")
        self.assertNotEqual(log.session_ref, "secret_sid_1234567890")
        self.assertTrue(log.session_ref)
        self.assertEqual(len(log.session_ref), 16)

    def test_log_acl_admin_read_only(self):
        log = self.env["ninassofts.session.guard.log"]._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="system",
            reason="idle_timeout",
            session_identifier="abc123",
        )
        # Admin can read
        log_admin = log.with_user(self.admin)
        self.assertEqual(log_admin.reason, "idle_timeout")

        # Non-admin cannot read
        log_user = log.with_user(self.user)
        with self.assertRaises(AccessError):
            _ = log_user.read(["reason"])

        # Non-admin cannot create directly
        with self.assertRaises(AccessError):
            self.env["ninassofts.session.guard.log"].with_user(self.user).create(
                {
                    "user_id": self.user.id,
                    "actor_kind": "user",
                    "reason": "self",
                    "occurred_at": fields.Datetime.now(),
                    "result": "done",
                }
            )

    def test_purge_logs_respects_retention(self):
        self._set_settings(enabled=True, timeout=30, retention=10)
        old = self.env["ninassofts.session.guard.log"]._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="system",
            reason="idle_timeout",
            session_identifier="old",
        )
        old.sudo().write({"occurred_at": fields.Datetime.now() - timedelta(days=30)})
        recent = self.env["ninassofts.session.guard.log"]._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="system",
            reason="idle_timeout",
            session_identifier="recent",
        )
        self.env["ninassofts.session.guard.log"].cron_session_guard_purge_logs()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
