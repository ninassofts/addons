from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleMailActivityTypeCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ActivityType = cls.env["mail.activity.type"]
        cls.Activity = cls.env["mail.activity"]
        cls.Wizard = cls.env["ninassofts.stale.mail.activity.type.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.mail.activity.type.cleanup.log"]
        cls.partner = cls.env["res.partner"].create({"name": "Cleanup Test Partner"})

        cls.type_stale = cls.ActivityType.create({"name": "Stale Type Test"})
        cls.type_never_used = cls.ActivityType.create({"name": "Never Used Type Test"})
        cls.type_recent = cls.ActivityType.create({"name": "Recent Type Test"})

        old_deadline = fields.Date.today() - timedelta(days=400)
        recent_deadline = fields.Date.today() - timedelta(days=5)

        cls.Activity.create(
            {
                "res_model_id": cls.env["ir.model"]._get_id("res.partner"),
                "res_id": cls.partner.id,
                "activity_type_id": cls.type_stale.id,
                "date_deadline": old_deadline,
                "summary": "Old activity",
                "user_id": cls.env.user.id,
            }
        )
        cls.Activity.create(
            {
                "res_model_id": cls.env["ir.model"]._get_id("res.partner"),
                "res_id": cls.partner.id,
                "activity_type_id": cls.type_recent.id,
                "date_deadline": recent_deadline,
                "summary": "Recent activity",
                "user_id": cls.env.user.id,
            }
        )

    def _run_preview(self, **vals):
        wizard = self.Wizard.create(vals)
        wizard.action_preview()
        return wizard

    def test_preview_finds_stale_and_never_used_and_excludes_recent(self):
        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        type_ids = set(wizard.line_ids.mapped("activity_type_id").ids)

        self.assertIn(self.type_stale.id, type_ids)
        self.assertIn(self.type_never_used.id, type_ids)
        self.assertNotIn(self.type_recent.id, type_ids)

        stale_line = wizard.line_ids.filtered(lambda l: l.activity_type_id == self.type_stale)
        never_line = wizard.line_ids.filtered(lambda l: l.activity_type_id == self.type_never_used)
        self.assertEqual(stale_line.reason, "stale")
        self.assertEqual(never_line.reason, "never_used")

    def test_preview_excludes_never_used_when_disabled(self):
        wizard = self._run_preview(threshold_days=365, include_never_used=False)
        type_ids = set(wizard.line_ids.mapped("activity_type_id").ids)

        self.assertIn(self.type_stale.id, type_ids)
        self.assertNotIn(self.type_never_used.id, type_ids)

    def test_archive_selected_archives_and_logs(self):
        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        # Keep only the stale type selected to make assertion precise.
        wizard.line_ids.filtered(lambda l: l.activity_type_id != self.type_stale).write({"selected": False})

        action = wizard.action_archive_selected()
        self.assertEqual(action.get("type"), "ir.actions.client")

        self.type_stale.invalidate_recordset()
        self.assertFalse(self.type_stale.active)

        log = self.Log.search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.archived_count, 1)
        self.assertEqual(log.skipped_count, 0)
        self.assertIn("Archived activity types", log.detail)

    def test_server_side_recheck_blocks_recent_activity(self):
        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        stale_line = wizard.line_ids.filtered(lambda l: l.activity_type_id == self.type_stale)
        wizard.line_ids.filtered(lambda l: l.id != stale_line.id).write({"selected": False})

        # Create a recent activity after preview: server-side recheck must block archiving.
        self.Activity.create(
            {
                "res_model_id": self.env["ir.model"]._get_id("res.partner"),
                "res_id": self.partner.id,
                "activity_type_id": self.type_stale.id,
                "date_deadline": fields.Date.today(),
                "summary": "Recent blocking activity",
                "user_id": self.env.user.id,
            }
        )

        wizard.action_archive_selected()
        self.type_stale.invalidate_recordset()
        self.assertTrue(self.type_stale.active)

        log = self.Log.search([], limit=1, order="id desc")
        self.assertEqual(log.archived_count, 0)
        self.assertEqual(log.skipped_count, 1)
        self.assertIn("Recent activity found", log.detail)

    def test_export_csv_returns_download_action(self):
        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))

    def test_negative_threshold_raises(self):
        wizard = self.Wizard.create({"threshold_days": -1, "include_never_used": True})
        with self.assertRaises(UserError):
            wizard.action_preview()
