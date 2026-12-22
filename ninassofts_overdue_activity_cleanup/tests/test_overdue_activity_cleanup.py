# -*- coding: utf-8 -*-
# Best-effort port to Odoo 20.0 from 18.0.
# TODO(20.0): Run on Odoo 20 and confirm mail.activity creation/done/cancel behavior and ACL expectations.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOverdueActivityCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin_user = cls.env.ref("base.user_admin")
        cls.demo_user = cls.env.ref("base.user_demo")
        # Ensure demo user is an internal user but not system admin.
        cls.demo_user.write({"groups_id": [(6, 0, [cls.env.ref("base.group_user").id])]})

        cls.partner = cls.env["res.partner"].create({"name": "Overdue Cleanup Test Partner"})
        cls.activity_type = cls.env["mail.activity.type"].search([], limit=1)
        if not cls.activity_type:
            cls.activity_type = cls.env["mail.activity.type"].create({"name": "Test Call"})

        cls.today = fields.Date.context_today(cls.env.user)
        cls.overdue_date = cls.today - timedelta(days=120)
        cls.recent_date = cls.today - timedelta(days=5)

    def _create_activity(self, user, deadline, name="Overdue activity", target=None):
        target = target or self.partner
        return self.env["mail.activity"].with_user(self.admin_user).create(
            {
                "res_model_id": self.env["ir.model"]._get(target._name).id,
                "res_id": target.id,
                "activity_type_id": self.activity_type.id,
                "summary": name,
                "user_id": user.id,
                "date_deadline": deadline,
            }
        )

    def _new_wizard(self, **vals):
        wizard = self.env["ninassofts.overdue.activity.cleanup.wizard"].with_user(self.admin_user).create(vals)
        return wizard

    def test_compute_preview_returns_overdue_only_and_no_write(self):
        overdue = self._create_activity(self.admin_user, self.overdue_date, name="Old overdue")
        recent = self._create_activity(self.admin_user, self.recent_date, name="Recent")

        wizard = self._new_wizard(threshold_days=90)
        action = wizard.action_compute_preview()

        self.assertEqual(action.get("res_model"), "ninassofts.overdue.activity.cleanup.wizard")
        self.assertIn(overdue.id, wizard.line_ids.mapped("activity_id").ids)
        self.assertNotIn(recent.id, wizard.line_ids.mapped("activity_id").ids)
        # Dry-run: activities are unchanged.
        self.assertTrue(overdue.exists())
        self.assertEqual(overdue.summary, "Old overdue")
        self.assertEqual(overdue.date_deadline, self.overdue_date)

    def test_mark_done_marks_selected_only(self):
        overdue_done = self._create_activity(self.admin_user, self.overdue_date, name="To done")
        overdue_keep = self._create_activity(self.admin_user, self.overdue_date, name="Keep")

        wizard = self._new_wizard(threshold_days=90)
        wizard.action_compute_preview()
        line_done = wizard.line_ids.filtered(lambda l: l.activity_id == overdue_done)
        line_keep = wizard.line_ids.filtered(lambda l: l.activity_id == overdue_keep)
        self.assertTrue(line_done)
        self.assertTrue(line_keep)
        line_keep.selected = False

        wizard.action_mark_done()

        self.assertFalse(overdue_done.exists(), "Selected overdue activity should be marked done/closed")
        self.assertTrue(overdue_keep.exists(), "Unselected activity should remain")

        log = self.env["ninassofts.overdue.activity.cleanup.log"].search(
            [("action_type", "=", "done")], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertEqual(log.processed_count, 1)

    def test_cancel_unlinks_selected_only(self):
        overdue_cancel = self._create_activity(self.admin_user, self.overdue_date, name="To cancel")
        overdue_keep = self._create_activity(self.admin_user, self.overdue_date, name="Keep")

        wizard = self._new_wizard(threshold_days=90)
        wizard.action_compute_preview()
        wizard.line_ids.filtered(lambda l: l.activity_id == overdue_cancel).selected = True
        wizard.line_ids.filtered(lambda l: l.activity_id == overdue_keep).selected = False

        wizard.action_cancel_activities()

        self.assertFalse(overdue_cancel.exists(), "Selected overdue activity should be cancelled (unlinked)")
        self.assertTrue(overdue_keep.exists(), "Unselected activity should remain")

        log = self.env["ninassofts.overdue.activity.cleanup.log"].search(
            [("action_type", "=", "cancel")], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertEqual(log.processed_count, 1)

    def test_archived_assignee_filter(self):
        archived_user = self.env["res.users"].with_user(self.admin_user).create(
            {
                "name": "Archived Assignee",
                "login": "archived_assignee_cleanup_test@example.com",
                "email": "archived_assignee_cleanup_test@example.com",
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        archived_activity = self._create_activity(archived_user, self.overdue_date, name="Archived user activity")
        active_activity = self._create_activity(self.admin_user, self.overdue_date, name="Active user activity")
        archived_user.active = False

        wizard = self._new_wizard(threshold_days=90, only_archived_assignee=True)
        wizard.action_compute_preview()

        self.assertIn(archived_activity.id, wizard.line_ids.mapped("activity_id").ids)
        self.assertNotIn(active_activity.id, wizard.line_ids.mapped("activity_id").ids)

    def test_non_admin_cannot_access_wizard(self):
        with self.assertRaises(AccessError):
            self.env["ninassofts.overdue.activity.cleanup.wizard"].with_user(self.demo_user).create(
                {"threshold_days": 90}
            )

    def test_cron_disabled_by_default_and_safe(self):
        cron = self.env.ref("ninassofts_overdue_activity_cleanup.ir_cron_overdue_activity_cleanup")
        self.assertFalse(cron.active)

        overdue = self._create_activity(self.admin_user, self.overdue_date, name="Cron candidate")
        # Cron method should be safe dry-run and not modify activities.
        self.env["ninassofts.overdue.activity.cleanup.log"]._cron_overdue_activity_cleanup()
        self.assertTrue(overdue.exists())

        # When explicitly enabled via config param, it logs a dry-run count but still no destructive action.
        self.env["ir.config_parameter"].sudo().set_param(
            "ninassofts_overdue_activity_cleanup.cron_enabled", "True"
        )
        self.env["ir.config_parameter"].sudo().set_param(
            "ninassofts_overdue_activity_cleanup.threshold_days", "90"
        )
        self.env["ninassofts.overdue.activity.cleanup.log"]._cron_overdue_activity_cleanup()
        self.assertTrue(overdue.exists())
        log = self.env["ninassofts.overdue.activity.cleanup.log"].search(
            [("mode", "=", "cron"), ("action_type", "=", "preview")], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertGreaterEqual(log.candidate_count, 1)
        self.assertEqual(log.processed_count, 0)
