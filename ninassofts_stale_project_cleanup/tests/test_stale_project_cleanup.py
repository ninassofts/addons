# -*- coding: utf-8 -*-
# Ported to Odoo 20.0 (best-effort). TODO 20.0: run on an Odoo 20 runtime to confirm
# project/task APIs, invalidate_recordset behavior, and test fixtures.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleProjectCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Project = cls.env["project.project"]
        cls.Task = cls.env["project.task"]
        cls.Stage = cls.env["project.task.type"]
        cls.Partner = cls.env["res.partner"]
        cls.Wizard = cls.env["ninassofts.stale.project.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.project.cleanup.log"]

        cls.manager = cls.env.ref("base.user_admin")
        cls.partner = cls.Partner.create({"name": "Stale Project Customer"})

        cls.stage_open = cls.Stage.create({"name": "Open", "sequence": 1, "fold": False})
        cls.stage_done = cls.Stage.create({"name": "Done", "sequence": 99, "fold": True})

        cls.old_date = fields.Datetime.now() - timedelta(days=200)
        cls.recent_date = fields.Datetime.now() - timedelta(days=5)

        cls.project_stale = cls.Project.create({
            "name": "Stale Project",
            "user_id": cls.manager.id,
            "partner_id": cls.partner.id,
        })
        cls.project_recent = cls.Project.create({
            "name": "Recent Project",
            "user_id": cls.manager.id,
            "partner_id": cls.partner.id,
        })
        cls.project_stale_open_task = cls.Project.create({
            "name": "Stale Project With Open Task",
            "user_id": cls.manager.id,
            "partner_id": cls.partner.id,
        })
        cls.project_stale_folded_task = cls.Project.create({
            "name": "Stale Project With Folded Task Only",
            "user_id": cls.manager.id,
            "partner_id": cls.partner.id,
        })

        # Open task on stale project -> should block archiving when option is on.
        cls.task_open = cls.Task.create({
            "name": "Open Task",
            "project_id": cls.project_stale_open_task.id,
            "stage_id": cls.stage_open.id,
        })
        # Folded task only -> should NOT block archiving.
        cls.task_folded = cls.Task.create({
            "name": "Folded Task",
            "project_id": cls.project_stale_folded_task.id,
            "stage_id": cls.stage_done.id,
        })

        # Force deterministic dates.
        cls._force_project_dates(cls.project_stale, cls.old_date)
        cls._force_project_dates(cls.project_recent, cls.recent_date)
        cls._force_project_dates(cls.project_stale_open_task, cls.old_date)
        cls._force_project_dates(cls.project_stale_folded_task, cls.old_date)

    @classmethod
    def _force_project_dates(cls, project, dt):
        cls.env.cr.execute(
            """
            UPDATE project_project
               SET create_date = %s,
                   write_date = %s
             WHERE id = %s
            """,
            (dt, dt, project.id),
        )
        project.invalidate_recordset(["create_date", "write_date"])

    def _make_wizard(self, **vals):
        base = {
            "threshold_days": 90,
            "date_basis": "write_date",
            "exclude_with_open_tasks": True,
        }
        base.update(vals)
        return self.Wizard.create(base)

    def test_preview_finds_stale_and_excludes_recent(self):
        wizard = self._make_wizard()
        wizard.action_preview()

        project_ids = wizard.line_ids.mapped("project_id").ids
        self.assertIn(self.project_stale.id, project_ids)
        self.assertNotIn(self.project_recent.id, project_ids)

        dry_run_logs = self.Log.search([("mode", "=", "dry_run")])
        self.assertTrue(dry_run_logs)
        self.assertGreaterEqual(dry_run_logs[0].project_count, 1)

    def test_preview_excludes_project_with_open_tasks_by_default(self):
        wizard = self._make_wizard(exclude_with_open_tasks=True)
        wizard.action_preview()

        project_ids = wizard.line_ids.mapped("project_id").ids
        self.assertIn(self.project_stale.id, project_ids)
        self.assertIn(self.project_stale_folded_task.id, project_ids)
        self.assertNotIn(self.project_stale_open_task.id, project_ids)

    def test_preview_includes_project_with_open_tasks_when_option_disabled(self):
        wizard = self._make_wizard(exclude_with_open_tasks=False)
        wizard.action_preview()

        project_ids = wizard.line_ids.mapped("project_id").ids
        self.assertIn(self.project_stale_open_task.id, project_ids)

    def test_archive_selected_archives_only_selected_and_rechecks(self):
        wizard = self._make_wizard(exclude_with_open_tasks=True)
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.project_id == self.project_stale)
        self.assertTrue(line)
        # Keep only the target project selected.
        for l in wizard.line_ids:
            l.selected = (l.project_id == self.project_stale)

        wizard.action_archive_selected()

        self.project_stale.invalidate_recordset(["active"])
        self.project_recent.invalidate_recordset(["active"])
        self.project_stale_open_task.invalidate_recordset(["active"])
        self.project_stale_folded_task.invalidate_recordset(["active"])

        self.assertFalse(self.project_stale.active, "Selected stale project should be archived")
        self.assertTrue(self.project_recent.active, "Recent project must remain active")
        self.assertTrue(self.project_stale_open_task.active, "Project with open task must remain active")
        self.assertTrue(self.project_stale_folded_task.active, "Unselected stale project must remain active")

        archive_logs = self.Log.search([("mode", "=", "archive")], limit=1)
        self.assertTrue(archive_logs)
        self.assertEqual(archive_logs.project_count, 1)
        self.assertIn(self.project_stale, archive_logs.project_ids)

    def test_archive_skips_project_no_longer_stale_server_side_recheck(self):
        wizard = self._make_wizard(exclude_with_open_tasks=True)
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.project_id == self.project_stale)
        self.assertTrue(line)
        for l in wizard.line_ids:
            l.selected = (l.project_id == self.project_stale)

        # Make project recent after preview (simulates concurrent update).
        recent = fields.Datetime.now() - timedelta(days=1)
        self._force_project_dates(self.project_stale, recent)

        wizard.action_archive_selected()
        self.project_stale.invalidate_recordset(["active"])

        self.assertTrue(self.project_stale.active, "Project no longer stale must not be archived")
        archive_log = self.Log.search([("mode", "=", "archive")], limit=1)
        self.assertEqual(archive_log.project_count, 0)

    def test_export_csv_returns_download_action(self):
        wizard = self._make_wizard()
        wizard.action_preview()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        attachment = self.env["ir.attachment"].search([
            ("res_model", "=", "ninassofts.stale.project.cleanup.wizard"),
            ("res_id", "=", wizard.id),
        ], limit=1)
        self.assertTrue(attachment)
        self.assertEqual(attachment.mimetype, "text/csv")

    def test_threshold_must_be_positive(self):
        with self.assertRaises(UserError):
            self._make_wizard(threshold_days=0).action_preview()

    def test_cron_archives_with_defaults_and_is_conservative(self):
        self.Log.cron_archive_stale_projects(
            threshold_days=90,
            date_basis="write_date",
            exclude_with_open_tasks=True,
        )

        self.project_stale.invalidate_recordset(["active"])
        self.project_recent.invalidate_recordset(["active"])
        self.project_stale_open_task.invalidate_recordset(["active"])
        self.project_stale_folded_task.invalidate_recordset(["active"])

        self.assertFalse(self.project_stale.active)
        self.assertTrue(self.project_recent.active)
        self.assertTrue(self.project_stale_open_task.active)
        self.assertFalse(self.project_stale_folded_task.active)
