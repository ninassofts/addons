# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleTaskCleanup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Stale Cleanup Test Project"})
        cls.stage_open = cls.env["project.task.type"].create({"name": "Open", "fold": False, "sequence": 1})
        cls.stage_done = cls.env["project.task.type"].create({"name": "Done", "fold": True, "sequence": 99})

        old_dt = fields.Datetime.now() - timedelta(days=120)
        recent_dt = fields.Datetime.now() - timedelta(days=2)

        cls.task_old_open = cls.env["project.task"].create({
            "name": "Old Open Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.task_recent_open = cls.env["project.task"].create({
            "name": "Recent Open Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_open.id,
        })
        cls.task_old_done = cls.env["project.task"].create({
            "name": "Old Folded Task",
            "project_id": cls.project.id,
            "stage_id": cls.stage_done.id,
        })

        # Force dates for deterministic checks (write_date is managed by ORM but can be set via SQL in tests).
        cls.env.cr.execute(
            "UPDATE project_task SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id IN %s",
            (old_dt, old_dt, old_dt, (cls.task_old_open.id, cls.task_old_done.id)),
        )
        cls.env.cr.execute(
            "UPDATE project_task SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (recent_dt, recent_dt, recent_dt, cls.task_recent_open.id),
        )
        cls.env.invalidate_all()

    def test_preview_excludes_folded_by_default(self):
        log_model = self.env["ninassofts.stale.task.cleanup.log"]
        tasks = log_model.find_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            project_id=self.project.id,
            include_folded=False,
        )
        self.assertIn(self.task_old_open, tasks)
        self.assertNotIn(self.task_recent_open, tasks)
        self.assertNotIn(self.task_old_done, tasks)

    def test_include_folded_when_requested(self):
        log_model = self.env["ninassofts.stale.task.cleanup.log"]
        tasks = log_model.find_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            project_id=self.project.id,
            include_folded=True,
        )
        self.assertIn(self.task_old_open, tasks)
        self.assertIn(self.task_old_done, tasks)

    def test_archive_selected_archives_only_stale(self):
        wizard = self.env["ninassofts.stale.task.cleanup.wizard"].create({
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
            "include_folded": False,
        })
        wizard.action_preview()
        self.assertTrue(wizard.line_ids)
        wizard.action_archive_selected()

        self.assertFalse(self.task_old_open.active)
        self.assertTrue(self.task_recent_open.active)
        self.assertTrue(self.task_old_done.active)

        logs = self.env["ninassofts.stale.task.cleanup.log"].search([
            ("project_id", "=", self.project.id),
            ("mode", "=", "archive"),
        ])
        self.assertTrue(logs)
        self.assertIn(self.task_old_open, logs.mapped("task_ids"))
