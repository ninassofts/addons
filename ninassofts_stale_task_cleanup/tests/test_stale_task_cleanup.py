# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleTaskCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Project = cls.env["project.project"]
        cls.Task = cls.env["project.task"]
        cls.Stage = cls.env["project.task.type"]
        cls.Wizard = cls.env["ninassofts.stale.task.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.task.cleanup.log"]

        cls.project = cls.Project.create({"name": "Cleanup Test Project"})
        cls.stage_open = cls.Stage.create({"name": "Open", "sequence": 1, "fold": False})
        cls.stage_done = cls.Stage.create({"name": "Done", "sequence": 99, "fold": True})

        cls.user = cls.env.ref("base.user_admin")

        cls.old_date = fields.Datetime.now() - timedelta(days=120)
        cls.recent_date = fields.Datetime.now() - timedelta(days=2)

        cls.task_old_open = cls.Task.create({
            "name": "Old Open Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
            "user_ids": [(6, 0, [cls.user.id])],
        })
        cls.task_recent_open = cls.Task.create({
            "name": "Recent Open Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
            "user_ids": [(6, 0, [cls.user.id])],
        })
        cls.task_old_folded = cls.Task.create({
            "name": "Old Folded Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_done.id,
        })

        # Force deterministic dates (bypass automatic stage/date behaviors).
        cls._force_task_dates(cls.task_old_open, cls.old_date)
        cls._force_task_dates(cls.task_recent_open, cls.recent_date)
        cls._force_task_dates(cls.task_old_folded, cls.old_date)

    @classmethod
    def _force_task_dates(cls, task, dt):
        cls.env.cr.execute(
            """
            UPDATE project_task
               SET create_date = %s,
                   write_date = %s,
                   date_last_stage_update = %s
             WHERE id = %s
            """,
            (dt, dt, dt, task.id),
        )
        task.invalidate_recordset(["create_date", "write_date", "date_last_stage_update"])

    def _make_wizard(self, **vals):
        base = {
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
            "include_folded": False,
        }
        base.update(vals)
        return self.Wizard.create(base)

    def test_preview_excludes_folded_by_default(self):
        wizard = self._make_wizard(include_folded=False)
        wizard.action_preview()

        task_ids = wizard.line_ids.mapped("task_id").ids
        self.assertIn(self.task_old_open.id, task_ids)
        self.assertNotIn(self.task_recent_open.id, task_ids)
        self.assertNotIn(self.task_old_folded.id, task_ids)

        dry_run_logs = self.Log.search([("mode", "=", "dry_run"), ("project_id", "=", self.project.id)])
        self.assertTrue(dry_run_logs)
        self.assertEqual(dry_run_logs[0].task_count, 1)

    def test_preview_includes_folded_when_requested(self):
        wizard = self._make_wizard(include_folded=True)
        wizard.action_preview()

        task_ids = wizard.line_ids.mapped("task_id").ids
        self.assertIn(self.task_old_open.id, task_ids)
        self.assertIn(self.task_old_folded.id, task_ids)
        self.assertNotIn(self.task_recent_open.id, task_ids)

    def test_archive_selected_archives_only_selected_and_rechecks(self):
        wizard = self._make_wizard(include_folded=False)
        wizard.action_preview()
        self.assertEqual(len(wizard.line_ids), 1)

        # Deselect nothing, archive the selected old task.
        wizard.action_archive_selected()

        self.task_old_open.invalidate_recordset(["active"])
        self.task_recent_open.invalidate_recordset(["active"])
        self.task_old_folded.invalidate_recordset(["active"])

        self.assertFalse(self.task_old_open.active, "Old open task should be archived")
        self.assertTrue(self.task_recent_open.active, "Recent task must remain active")
        self.assertTrue(self.task_old_folded.active, "Folded task must remain active when excluded")

        archive_logs = self.Log.search([("mode", "=", "archive"), ("project_id", "=", self.project.id)])
        self.assertTrue(archive_logs)
        self.assertEqual(archive_logs[0].task_count, 1)
        self.assertIn(self.task_old_open, archive_logs[0].task_ids)

    def test_archive_skips_task_no_longer_stale_server_side_recheck(self):
        wizard = self._make_wizard(include_folded=False)
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.task_id == self.task_old_open)
        self.assertTrue(line)

        # Make task recent after preview (simulates concurrent update).
        recent = fields.Datetime.now() - timedelta(days=1)
        self._force_task_dates(self.task_old_open, recent)

        wizard.action_archive_selected()
        self.task_old_open.invalidate_recordset(["active"])

        self.assertTrue(self.task_old_open.active, "Task no longer stale must not be archived")
        archive_log = self.Log.search([("mode", "=", "archive"), ("project_id", "=", self.project.id)], limit=1)
        self.assertEqual(archive_log.task_count, 0)

    def test_export_csv_returns_download_action(self):
        wizard = self._make_wizard(include_folded=False)
        wizard.action_preview()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        attachment = self.env["ir.attachment"].search([
            ("res_model", "=", "ninassofts.stale.task.cleanup.wizard"),
            ("res_id", "=", wizard.id),
        ], limit=1)
        self.assertTrue(attachment)
        self.assertEqual(attachment.mimetype, "text/csv")

    def test_threshold_must_be_positive(self):
        with self.assertRaises(UserError):
            self._make_wizard(threshold_days=0).action_preview()

    def test_cron_archives_with_defaults_and_is_conservative(self):
        # Use cron method directly (cron record is disabled by default in data).
        self.Log.cron_archive_stale_tasks(threshold_days=30, date_basis="date_last_stage_update", include_folded=False)

        self.task_old_open.invalidate_recordset(["active"])
        self.task_old_folded.invalidate_recordset(["active"])
        self.task_recent_open.invalidate_recordset(["active"])

        self.assertFalse(self.task_old_open.active)
        self.assertTrue(self.task_old_folded.active)
        self.assertTrue(self.task_recent_open.active)
