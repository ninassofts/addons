from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestStaleProjectTaskTypeCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Stage = cls.env["project.task.type"]
        cls.Project = cls.env["project.project"]
        cls.Task = cls.env["project.task"]
        cls.Wizard = cls.env["ninassofts.stale.project.task.type.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.project.task.type.cleanup.log"]

        cls.project = cls.Project.create({"name": "Cleanup Test Project"})
        cls.unused_stage = cls.Stage.create({"name": "Unused Stage Test"})
        cls.used_stage = cls.Stage.create({"name": "Used Stage Test"})
        cls.task = cls.Task.create(
            {
                "name": "Task Using Stage",
                "project_id": cls.project.id,
                "stage_id": cls.used_stage.id,
            }
        )

    def _new_wizard_scanned(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_scan_finds_unused_and_excludes_used_stage(self):
        wizard = self._new_wizard_scanned()
        stage_ids = wizard.line_ids.mapped("stage_id").ids
        self.assertIn(self.unused_stage.id, stage_ids)
        self.assertNotIn(self.used_stage.id, stage_ids)

    def test_scan_excludes_stage_linked_by_project_ids(self):
        linked_stage = self.Stage.create(
            {
                "name": "Project Linked Stage Test",
                "project_ids": [(6, 0, [self.project.id])],
            }
        )
        wizard = self._new_wizard_scanned()
        stage_ids = wizard.line_ids.mapped("stage_id").ids
        self.assertNotIn(linked_stage.id, stage_ids)

    def test_cleanup_archives_unused_stage_and_logs(self):
        wizard = self._new_wizard_scanned()
        line = wizard.line_ids.filtered(lambda l: l.stage_id == self.unused_stage)
        self.assertTrue(line)
        line.selected = True
        # ensure only this line selected for deterministic assertion
        (wizard.line_ids - line).write({"selected": False})

        wizard.action_cleanup_selected()

        if "active" in self.unused_stage._fields:
            self.assertFalse(self.unused_stage.active)
            action = "archived"
        else:
            self.assertFalse(self.unused_stage.exists())
            action = "unlinked"

        log = self.Log.search(
            [
                ("stage_name", "=", "Unused Stage Test"),
                ("action", "=", action),
            ],
            limit=1,
            order="id desc",
        )
        self.assertTrue(log)
        self.assertEqual(log.reference_count, 0)

    def test_cleanup_server_side_recheck_skips_used_stage(self):
        # Build a wizard line manually to simulate stale preview.
        wizard = self.Wizard.create({})
        wizard.write(
            {
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "stage_id": self.used_stage.id,
                            "stage_name": self.used_stage.display_name,
                            "project_count": 0,
                            "task_count": 0,
                            "reference_count": 0,
                            "reference_details": "stale preview",
                            "selected": True,
                        },
                    )
                ],
                "scanned": True,
            }
        )

        wizard.action_cleanup_selected()

        self.assertTrue(self.used_stage.exists())
        if "active" in self.used_stage._fields:
            self.assertTrue(self.used_stage.active)

        log = self.Log.search(
            [
                ("stage_id", "=", self.used_stage.id),
                ("action", "=", "skipped"),
            ],
            limit=1,
            order="id desc",
        )
        self.assertTrue(log)
        self.assertGreater(log.reference_count, 0)

    def test_export_csv(self):
        wizard = self._new_wizard_scanned()
        self.assertTrue(wizard.line_ids)
        wizard.action_export_csv()
        self.assertTrue(wizard.export_file)
        self.assertEqual(wizard.export_filename, "stale_project_task_type_candidates.csv")

    def test_cleanup_without_selection_raises(self):
        wizard = self._new_wizard_scanned()
        wizard.line_ids.write({"selected": False})
        with self.assertRaises(UserError):
            wizard.action_cleanup_selected()
