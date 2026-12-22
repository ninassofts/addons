# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleTaskCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Log = cls.env["ninassofts.stale.task.cleanup.log"]
        cls.Wizard = cls.env["ninassofts.stale.task.cleanup.wizard"]
        cls.project = cls.env["project.project"].create({"name": "Stale Cleanup Test Project"})
        cls.stage_open = cls.env["project.task.type"].create({"name": "Open", "fold": False, "sequence": 1})
        cls.stage_done = cls.env["project.task.type"].create({"name": "Done", "fold": True, "sequence": 99})

        old_dt = fields.Datetime.now() - timedelta(days=120)
        recent_dt = fields.Datetime.now() - timedelta(days=2)

        cls.old_task = cls.env["project.task"].create({
            "name": "Old task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.recent_task = cls.env["project.task"].create({
            "name": "Recent task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.folded_old_task = cls.env["project.task"].create({
            "name": "Old folded task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_done.id,
        })

        # Force deterministic timestamps for date_basis=create_date tests.
        cls.env.cr.execute(
            "UPDATE project_task SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (old_dt, old_dt, old_dt, cls.old_task.id),
        )
        cls.env.cr.execute(
            "UPDATE project_task SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (recent_dt, recent_dt, recent_dt, cls.recent_task.id),
        )
        cls.env.cr.execute(
            "UPDATE project_task SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (old_dt, old_dt, old_dt, cls.folded_old_task.id),
        )
        cls.env["project.task"].invalidate_model()

    def test_find_stale_tasks_excludes_recent_and_folded_by_default(self):
        tasks = self.Log.find_stale_tasks(
            threshold_days=30,
            date_basis="create_date",
            project_id=self.project.id,
        )
        self.assertIn(self.old_task, tasks)
        self.assertNotIn(self.recent_task, tasks)
        self.assertNotIn(self.folded_old_task, tasks)

    def test_find_stale_tasks_can_include_folded(self):
        tasks = self.Log.find_stale_tasks(
            threshold_days=30,
            date_basis="create_date",
            project_id=self.project.id,
            include_folded=True,
        )
        self.assertIn(self.old_task, tasks)
        self.assertIn(self.folded_old_task, tasks)

    def test_wizard_preview_creates_log_and_does_not_archive(self):
        wizard = self.Wizard.create({
            "threshold_days": 30,
            "date_basis": "create_date",
            "project_id": self.project.id,
        })
        wizard.action_preview()
        self.assertTrue(self.old_task.active)
        self.assertTrue(any(line.task_id == self.old_task for line in wizard.line_ids))
        log = self.Log.search([("mode", "=", "dry_run")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertIn(self.old_task, log.task_ids)

    def test_wizard_archive_selected_archives_only_selected(self):
        wizard = self.Wizard.create({
            "threshold_days": 30,
            "date_basis": "create_date",
            "project_id": self.project.id,
        })
        wizard.action_preview()
        # keep only old_task selected
        for line in wizard.line_ids:
            line.selected = (line.task_id == self.old_task)
        wizard.action_archive_selected()
        self.assertFalse(self.old_task.active)
        self.assertTrue(self.recent_task.active)
        log = self.Log.search([("mode", "=", "archive")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.task_count, 1)
        self.assertIn(self.old_task, log.task_ids)

    def test_cron_archives_and_second_run_is_safe(self):
        # Cron has no project filter; it archives matching stale tasks globally.
        self.Log.cron_archive_stale_tasks(threshold_days=30, date_basis="create_date", include_folded=False)
        self.old_task.invalidate_recordset()
        self.assertFalse(self.old_task.active)

        # Second run should not fail and should not re-archive unnecessarily.
        self.Log.cron_archive_stale_tasks(threshold_days=30, date_basis="create_date", include_folded=False)
        last_log = self.Log.search([("mode", "=", "cron_archive")], limit=1, order="id desc")
        self.assertTrue(last_log)
