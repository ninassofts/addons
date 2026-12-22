# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): verify project.task fields (date_last_stage_update, user_ids),
# res.users group field name (groups_id vs group_ids), and stage model behavior on Odoo 20.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleTaskCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.project = cls.env["project.project"].create({"name": "Stale Task Project"})
        cls.stage_active = cls.env["project.task.type"].create({
            "name": "In Progress",
            "fold": False,
        })
        cls.stage_folded = cls.env["project.task.type"].create({
            "name": "Done",
            "fold": True,
        })
        cls.user = cls.env["res.users"].create({
            "name": "Task User",
            "login": "stale_task_user_test",
            "email": "stale_task_user@example.com",
            # TODO 20.0: verify groups_id field name on res.users.
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id, cls.env.ref("project.group_project_user").id])],
        })

    def _create_task(self, name, stage=None, create_date=None, date_last_stage_update=None, active=True):
        task = self.env["project.task"].create({
            "name": name,
            "project_id": self.project.id,
            "user_ids": [(6, 0, [self.user.id])],
            "stage_id": stage.id if stage else False,
            "active": active,
        })
        # Force dates for deterministic staleness tests.
        # SQL is used intentionally (parameterized): date_last_stage_update may be readonly/computed
        # depending on version; ORM write is not reliable for this test fixture setup.
        vals = {}
        if create_date:
            vals["create_date"] = create_date
        if date_last_stage_update:
            vals["date_last_stage_update"] = date_last_stage_update
        if vals:
            self.env.cr.execute(
                """
                UPDATE project_task
                   SET create_date = COALESCE(%s, create_date),
                       date_last_stage_update = COALESCE(%s, date_last_stage_update)
                 WHERE id = %s
                """,
                (vals.get("create_date"), vals.get("date_last_stage_update"), task.id),
            )
            task.invalidate_recordset()
        return task

    def _run_preview(self, threshold_days=30, date_basis="date_last_stage_update", include_folded=False):
        wizard = self.env["ninassofts.stale.task.cleanup.wizard"].create({
            "threshold_days": threshold_days,
            "date_basis": date_basis,
            "project_id": self.project.id,
            "include_folded": include_folded,
        })
        wizard.action_preview()
        return wizard

    def test_preview_excludes_folded_by_default_and_finds_stale(self):
        now = fields.Datetime.now()
        old_dt = now - timedelta(days=60)
        recent_dt = now - timedelta(days=5)

        old_open = self._create_task(
            "OLD-OPEN", stage=self.stage_active,
            create_date=old_dt, date_last_stage_update=old_dt,
        )
        old_folded = self._create_task(
            "OLD-FOLDED", stage=self.stage_folded,
            create_date=old_dt, date_last_stage_update=old_dt,
        )
        recent_open = self._create_task(
            "RECENT-OPEN", stage=self.stage_active,
            create_date=recent_dt, date_last_stage_update=recent_dt,
        )

        wizard = self._run_preview(threshold_days=30, date_basis="date_last_stage_update", include_folded=False)
        preview_tasks = wizard.line_ids.mapped("task_id")

        self.assertIn(old_open, preview_tasks)
        self.assertNotIn(old_folded, preview_tasks)
        self.assertNotIn(recent_open, preview_tasks)

    def test_preview_can_include_folded_when_requested(self):
        now = fields.Datetime.now()
        old_dt = now - timedelta(days=45)
        old_folded = self._create_task(
            "OLD-FOLDED", stage=self.stage_folded,
            create_date=old_dt, date_last_stage_update=old_dt,
        )
        wizard = self._run_preview(threshold_days=30, date_basis="date_last_stage_update", include_folded=True)
        self.assertIn(old_folded, wizard.line_ids.mapped("task_id"))

    def test_archive_selected_archives_and_logs_and_is_reversible(self):
        now = fields.Datetime.now()
        old_dt = now - timedelta(days=90)
        old_open = self._create_task(
            "TO-ARCHIVE", stage=self.stage_active,
            create_date=old_dt, date_last_stage_update=old_dt,
        )
        old_open_2 = self._create_task(
            "TO-KEEP-SELECTED-OFF", stage=self.stage_active,
            create_date=old_dt, date_last_stage_update=old_dt,
        )

        wizard = self._run_preview(threshold_days=30, date_basis="date_last_stage_update", include_folded=False)
        # Deselect one task.
        keep_line = wizard.line_ids.filtered(lambda l: l.task_id == old_open_2)
        self.assertTrue(keep_line)
        keep_line.selected = False

        wizard.action_archive_selected()

        self.assertFalse(old_open.active, "Selected stale task should be archived (active=False).")
        self.assertTrue(old_open_2.active, "Deselected task must remain active.")

        log = self.env["ninassofts.stale.task.cleanup.log"].search(
            [("mode", "=", "archive")], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertEqual(log.task_count, 1)
        self.assertIn(old_open, log.task_ids)
        self.assertNotIn(old_open_2, log.task_ids)

        # Reversible: unarchive manually.
        old_open.action_unarchive()
        self.assertTrue(old_open.active)

    def test_server_side_recheck_skips_recent_task(self):
        now = fields.Datetime.now()
        recent_dt = now - timedelta(days=2)
        recent = self._create_task(
            "RECENT", stage=self.stage_active,
            create_date=recent_dt, date_last_stage_update=recent_dt,
        )
        # Call service directly to simulate stale selection.
        log_model = self.env["ninassofts.stale.task.cleanup.log"]
        found = log_model.find_stale_tasks(
            threshold_days=30,
            date_basis="date_last_stage_update",
            project_id=self.project.id,
            include_folded=False,
        )
        self.assertNotIn(recent, found)

        # Also ensure archive wizard refuses empty selection.
        wizard = self.env["ninassofts.stale.task.cleanup.wizard"].create({
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
            "project_id": self.project.id,
        })
        with self.assertRaises(UserError):
            wizard.action_archive_selected()

    def test_export_csv_requires_preview(self):
        wizard = self.env["ninassofts.stale.task.cleanup.wizard"].create({
            "threshold_days": 30,
            "date_basis": "date_last_stage_update",
        })
        with self.assertRaises(UserError):
            wizard.action_export_csv()

