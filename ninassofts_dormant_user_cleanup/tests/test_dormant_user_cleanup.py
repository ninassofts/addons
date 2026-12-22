import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDormantUserCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.group_user = cls.env.ref("base.group_user")
        cls.group_system = cls.env.ref("base.group_system")

        cls.user_never_logged_in = cls.Users.create({
            "name": "Dormant Never Logged In",
            "login": "dormant_never_logged_in@example.com",
            "email": "dormant_never_logged_in@example.com",
            "groups_id": [(6, 0, [cls.group_user.id])],
        })
        cls.user_old_login = cls.Users.create({
            "name": "Dormant Old Login",
            "login": "dormant_old_login@example.com",
            "email": "dormant_old_login@example.com",
            "groups_id": [(6, 0, [cls.group_user.id])],
        })
        cls.user_recent_login = cls.Users.create({
            "name": "Recent Login User",
            "login": "recent_login_user@example.com",
            "email": "recent_login_user@example.com",
            "groups_id": [(6, 0, [cls.group_user.id])],
        })
        cls.user_admin = cls.Users.create({
            "name": "Admin Excluded",
            "login": "admin_excluded@example.com",
            "email": "admin_excluded@example.com",
            "groups_id": [(6, 0, [cls.group_user.id, cls.group_system.id])],
        })

        # Force login_date values for deterministic tests (login_date is readonly in ORM).
        now = fields.Datetime.now()
        cls._set_login_date(cls.user_old_login, now - timedelta(days=120))
        cls._set_login_date(cls.user_recent_login, now - timedelta(days=5))
        cls._set_login_date(cls.user_admin, now - timedelta(days=200))
        cls._set_login_date(cls.user_never_logged_in, False)

    @classmethod
    def _set_login_date(cls, user, value):
        """Set last login deterministically.

        In Odoo 18/19, `login_date` is a related field on res.users
        (`related='log_ids.create_date'`) and is not stored on res_users.
        The source of truth is res.users.log (create_uid/create_date).
        """
        cls.env.cr.execute("DELETE FROM res_users_log WHERE create_uid = %s", (user.id,))
        if value:
            cls.env.cr.execute(
                """
                INSERT INTO res_users_log (create_uid, create_date, write_uid, write_date)
                VALUES (%s, %s, %s, %s)
                """,
                (user.id, fields.Datetime.to_datetime(value), cls.env.uid, fields.Datetime.to_datetime(value)),
            )
        user.invalidate_recordset(["login_date"])

    def _make_wizard(self, **vals):
        defaults = {
            "threshold_days": 90,
            "include_never_logged_in": True,
            "include_inactive_since": True,
            "only_internal": True,
            "dry_run": True,
        }
        defaults.update(vals)
        return self.env["ninassofts.dormant.user.cleanup.wizard"].create(defaults)

    def test_preview_detects_never_logged_in_and_inactive(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()

        lines_by_user = {line.user_id.id: line for line in wizard.line_ids}
        self.assertIn(self.user_never_logged_in.id, lines_by_user)
        self.assertTrue(lines_by_user[self.user_never_logged_in.id].never_logged_in)
        self.assertFalse(lines_by_user[self.user_never_logged_in.id].is_protected)

        self.assertIn(self.user_old_login.id, lines_by_user)
        self.assertFalse(lines_by_user[self.user_old_login.id].never_logged_in)
        self.assertGreaterEqual(lines_by_user[self.user_old_login.id].days_inactive, 90)

        self.assertNotIn(self.user_recent_login.id, lines_by_user)

    def test_protected_users_are_not_selectable(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()
        lines_by_user = {line.user_id.id: line for line in wizard.line_ids}

        # Admin group member should be present as protected (if matched) but not selectable.
        if self.user_admin.id in lines_by_user:
            self.assertTrue(lines_by_user[self.user_admin.id].is_protected)
            self.assertFalse(lines_by_user[self.user_admin.id].selected)

        # Current user must not be selectable if it appears.
        if self.env.user.id in lines_by_user:
            self.assertTrue(lines_by_user[self.env.user.id].is_protected)
            self.assertFalse(lines_by_user[self.env.user.id].selected)

    def test_portal_share_users_excluded(self):
        portal_group = self.env.ref("base.group_portal")
        portal_user = self.Users.create({
            "name": "Portal Dormant",
            "login": "portal_dormant@example.com",
            "email": "portal_dormant@example.com",
            "groups_id": [(6, 0, [portal_group.id])],
        })
        self._set_login_date(portal_user, False)

        wizard = self._make_wizard()
        wizard.action_compute_preview()
        self.assertNotIn(portal_user.id, wizard.line_ids.mapped("user_id").ids)

    def test_dry_run_does_not_archive(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()
        self.assertTrue(self.user_never_logged_in.active)
        self.assertTrue(self.user_old_login.active)

    def test_archive_selected_archives_only_eligible_and_creates_log(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()

        # Keep only the two intended targets selected.
        for line in wizard.line_ids:
            line.selected = line.user_id.id in (self.user_never_logged_in.id, self.user_old_login.id)

        wizard.action_archive_selected()

        self.assertFalse(self.user_never_logged_in.active)
        self.assertFalse(self.user_old_login.active)
        self.assertTrue(self.user_recent_login.active)
        self.assertTrue(self.user_admin.active)

        log = self.env["ninassofts.dormant.user.log"].search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.mode, "manual")
        self.assertEqual(log.archived_count, 2)
        self.assertIn(self.user_never_logged_in.id, log.archived_user_ids.ids)
        self.assertIn(self.user_old_login.id, log.archived_user_ids.ids)
        self.assertIn("dormant_never_logged_in@example.com", log.archived_logins)

    def test_archive_rechecks_protected_server_side(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()
        # Force-select admin line if present to simulate tampering.
        admin_line = wizard.line_ids.filtered(lambda l: l.user_id.id == self.user_admin.id)
        if admin_line:
            admin_line.write({"selected": True, "is_protected": False})

        wizard.action_archive_selected()
        self.assertTrue(self.user_admin.active)

    def test_export_csv_returns_download_action(self):
        wizard = self._make_wizard()
        wizard.action_compute_preview()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        self.assertTrue(wizard.csv_file)
        content = base64.b64decode(wizard.csv_file).decode("utf-8-sig")
        self.assertIn("Login", content)
        self.assertIn("dormant_never_logged_in@example.com", content)

    def test_cron_is_disabled_by_default(self):
        cron = self.env.ref("ninassofts_dormant_user_cleanup.ir_cron_ninassofts_dormant_user_cleanup")
        self.assertFalse(cron.active)

    def test_cron_archives_eligible_and_logs(self):
        # Ensure admin is protected by default settings
        self.env["ir.config_parameter"].sudo().set_param(
            "ninassofts_dormant_user_cleanup.threshold_days", "90"
        )
        admin_group = self.env.ref("base.group_system")
        self.env["ir.config_parameter"].sudo().set_param(
            "ninassofts_dormant_user_cleanup.exclude_group_ids", str(admin_group.id)
        )

        self.env["ninassofts.dormant.user.cleanup.wizard"]._cron_archive_dormant_users()

        self.assertFalse(self.user_never_logged_in.active)
        self.assertFalse(self.user_old_login.active)
        self.assertTrue(self.user_recent_login.active)
        self.assertTrue(self.user_admin.active)

        log = self.env["ninassofts.dormant.user.log"].search([("mode", "=", "cron")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertGreaterEqual(log.archived_count, 2)
