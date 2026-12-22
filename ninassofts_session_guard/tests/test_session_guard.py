from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSessionGuard(TransactionCase):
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
        cls.Session = cls.env["ninassofts.session.guard.session"]
        cls.Log = cls.env["ninassofts.session.guard.log"]

    def _set_settings(self, enabled, timeout, retention=180):
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ninassofts_session_guard.enabled", "True" if enabled else "False")
        icp.set_param("ninassofts_session_guard.timeout_minutes", str(timeout))
        icp.set_param("ninassofts_session_guard.log_retention_days", str(retention))

    def _create_session(self, user=None, session_ref="abcd1234abcd1234", last_activity=None, revoked=False):
        user = user or self.user
        return self.Session.sudo().create(
            {
                "user_id": user.id,
                "session_ref": session_ref,
                "last_activity": last_activity or fields.Datetime.now(),
                "ip_address": "127.0.0.1",
                "user_agent": "TestAgent/1.0",
                "revoked": revoked,
            }
        )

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
        log = self.Log._log_event(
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

    def test_log_accepts_precomputed_session_ref(self):
        log = self.Log._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="admin",
            reason="admin_revoke",
            session_ref="deadbeefdeadbeef",
            result="done",
        )
        self.assertEqual(log.session_ref, "deadbeefdeadbeef")

    def test_log_acl_admin_read_only(self):
        log = self.Log._log_event(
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
            self.Log.with_user(self.user).create(
                {
                    "user_id": self.user.id,
                    "actor_kind": "user",
                    "reason": "self",
                    "occurred_at": fields.Datetime.now(),
                    "result": "done",
                }
            )

    def test_session_acl_admin_read_only(self):
        session = self._create_session()
        # Admin can read
        self.assertEqual(session.with_user(self.admin).user_id.id, self.user.id)
        # Non-admin cannot read
        with self.assertRaises(AccessError):
            _ = session.with_user(self.user).read(["session_ref"])
        # Non-admin cannot create directly
        with self.assertRaises(AccessError):
            self.Session.with_user(self.user).create(
                {
                    "user_id": self.user.id,
                    "session_ref": "ffff1111ffff1111",
                    "last_activity": fields.Datetime.now(),
                }
            )

    def test_purge_logs_respects_retention(self):
        self._set_settings(enabled=True, timeout=30, retention=10)
        old = self.Log._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="system",
            reason="idle_timeout",
            session_identifier="old",
        )
        old.sudo().write({"occurred_at": fields.Datetime.now() - timedelta(days=30)})
        recent = self.Log._log_event(
            target_user=self.user,
            actor_user=self.admin,
            actor_kind="system",
            reason="idle_timeout",
            session_identifier="recent",
        )
        self.Log.cron_session_guard_purge_logs()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())

    def test_revoke_sessions_marks_revoked_and_logs(self):
        session = self._create_session(session_ref="sessref000000001")
        count = session._revoke_sessions(
            reason="admin_force",
            actor_user=self.admin,
            actor_kind="admin",
            details="test revoke",
        )
        self.assertEqual(count, 1)
        session.invalidate_recordset()
        self.assertTrue(session.revoked)
        self.assertEqual(session.revoke_reason, "admin_force")
        self.assertEqual(session.actor_user_id, self.admin)
        self.assertTrue(session.revoked_at)
        log = self.Log.search([("user_id", "=", self.user.id), ("reason", "=", "admin_force")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.session_ref, "sessref000000001")
        self.assertEqual(log.actor_kind, "admin")

    def test_force_logout_revokes_active_sessions(self):
        self._set_settings(enabled=True, timeout=30)
        s1 = self._create_session(session_ref="sessref00000000a")
        s2 = self._create_session(session_ref="sessref00000000b")
        already_revoked = self._create_session(session_ref="sessref00000000c", revoked=True)

        self.user.with_user(self.admin).action_session_guard_force_logout()

        s1.invalidate_recordset()
        s2.invalidate_recordset()
        already_revoked.invalidate_recordset()
        self.assertTrue(s1.revoked)
        self.assertTrue(s2.revoked)
        self.assertTrue(already_revoked.revoked)
        logs = self.Log.search([("user_id", "=", self.user.id), ("reason", "=", "admin_force")])
        # 2 active sessions revoked -> 2 logs
        self.assertEqual(len(logs), 2)

    def test_force_logout_no_session_logs_skipped(self):
        self._set_settings(enabled=True, timeout=30)
        self.user.with_user(self.admin).action_session_guard_force_logout()
        log = self.Log.search([("user_id", "=", self.user.id), ("reason", "=", "admin_force")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.result, "skipped")

    def test_cron_expires_inactive_sessions(self):
        self._set_settings(enabled=True, timeout=10)
        old = self._create_session(
            session_ref="oldsession000001",
            last_activity=fields.Datetime.now() - timedelta(minutes=30),
        )
        fresh = self._create_session(
            session_ref="freshsession0001",
            last_activity=fields.Datetime.now() - timedelta(minutes=2),
        )
        revoked_count = self.Session.cron_session_guard_expire_inactive()
        self.assertEqual(revoked_count, 1)
        old.invalidate_recordset()
        fresh.invalidate_recordset()
        self.assertTrue(old.revoked)
        self.assertEqual(old.revoke_reason, "idle_timeout")
        self.assertFalse(fresh.revoked)
        log = self.Log.search([("user_id", "=", self.user.id), ("reason", "=", "idle_timeout")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.actor_kind, "cron")

    def test_cron_disabled_does_nothing(self):
        self._set_settings(enabled=False, timeout=10)
        old = self._create_session(
            session_ref="oldsession000002",
            last_activity=fields.Datetime.now() - timedelta(minutes=30),
        )
        revoked_count = self.Session.cron_session_guard_expire_inactive()
        self.assertEqual(revoked_count, 0)
        old.invalidate_recordset()
        self.assertFalse(old.revoked)
