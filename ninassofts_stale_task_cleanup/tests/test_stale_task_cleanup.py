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
        cls.Stage = cls.env["project.task.type"]
        cls.Task = cls.env["project.task"]
        cls.Log = cls.env["ninassofts.stale.task.cleanup.log"]
        cls.Wizard = cls.env["ninassofts.stale.task.cleanup.wizard"]

        cls.project = cls.Project.create({"name": "Cleanup Test Project"})
        cls.stage_open = cls.Stage.create({"name": "Open", "fold": False, "sequence": 1})
        cls.stage_done = cls.Stage.create({"name": "Done", "fold": True, "sequence": 99})

        cls.old_dt = fields.Datetime.now() - timedelta(days=120)
        cls.recent_dt = fields.Datetime.now() - timedelta(days=2)

        cls.task_old_open = cls.Task.create({
            "name": "Old open task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.task_recent_open = cls.Task.create({
            "name": "Recent open task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.task_old_folded = cls.Task.create({
            "name": "Old folded task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_done.id,
        })

        # Force deterministic dates for the date basis used in tests.
        for task in (cls.task_old_open, cls.task_old_folded):
            task.write({"date_last_stage_update": cls.old_dt})
        cls.task_recent_open.write({"date_last_stage_update": cls.recent_dt})

    def test_find_stale_tasks_excludes_folded_by_default(self):
        tasks = self.Log.find_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            project_id=self.project.id,
            include_folded=False,
        )
        self.assertIn(self.task_old_open, tasks)
        self.assertNotIn(self.task_recent_open, tasks)
        self.assertNotIn(self.task_old_folded, tasks)

    def test_find_stale_tasks_can_include_folded(self):
        tasks = self.Log.find_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            project_id=self.project.id,
            include_folded=True,
        )
        self.assertIn(self.task_old_open, tasks)
        self.assertIn(self.task_old_folded, tasks)
        self.assertNotIn(self.task_recent_open, tasks)

    def test_wizard_preview_is_dry_run_and_creates_log(self):
        wizard = self.Wizard.create({
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
            "include_folded": False,
        })
        wizard.action_preview()

        self.assertEqual(wizard.preview_count, 1)
        self.assertEqual(wizard.selected_count, 1)
        self.assertTrue(self.task_old_open.active)
        self.assertTrue(self.task_old_folded.active)

        log = self.Log.search([("mode", "=", "dry_run")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.task_count, 1)
        self.assertIn(self.task_old_open, log.task_ids)

    def test_archive_selected_archives_only_selected_stale_task(self):
        wizard = self.Wizard.create({
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
            "include_folded": False,
        })
        wizard.action_preview()
        self.assertEqual(len(wizard.line_ids), 1)
        wizard.action_archive_selected()

        self.assertFalse(self.task_old_open.active)
        self.assertTrue(self.task_recent_open.active)
        self.assertTrue(self.task_old_folded.active)

        log = self.Log.search([("mode", "=", "archive")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.task_count, 1)
        self.assertIn(self.task_old_open, log.task_ids)

    def test_threshold_must_be_positive(self):
        wizard = self.Wizard.create({
            "threshold_days": 0,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
        })
        with self.assertRaises(UserError):
            wizard.action_preview()

    def test_cron_archives_stale_tasks_and_logs(self):
        self.Log.cron_archive_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            include_folded=False,
        )
        self.assertFalse(self.task_old_open.active)
        self.assertTrue(self.task_old_folded.active)

        log = self.Log.search([("mode", "=", "cron_archive")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.task_count, 1)
        self.assertIn(self.task_old_open, log.task_ids)
