from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleProjectTagCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["project.tags"]
        cls.Project = cls.env["project.project"]
        cls.Task = cls.env["project.task"]
        cls.Wizard = cls.env["ninassofts.stale.project.tag.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.project.tag.cleanup.log"]

        cls.tag_unused = cls.Tag.create({"name": "Unused Tag Test"})
        cls.tag_used_task = cls.Tag.create({"name": "Used By Task Tag Test"})
        cls.tag_used_project = cls.Tag.create({"name": "Used By Project Tag Test"})

        cls.project = cls.Project.create(
            {
                "name": "Cleanup Test Project",
                "tag_ids": [(6, 0, cls.tag_used_project.ids)],
            }
        )
        cls.task = cls.Task.create(
            {
                "name": "Cleanup Test Task",
                "project_id": cls.project.id,
                "tag_ids": [(6, 0, cls.tag_used_task.ids)],
            }
        )

    def test_scan_finds_unused_and_excludes_used(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        tag_ids = wizard.line_ids.mapped("tag_id").ids
        self.assertIn(self.tag_unused.id, tag_ids)
        self.assertNotIn(self.tag_used_task.id, tag_ids)
        self.assertNotIn(self.tag_used_project.id, tag_ids)

    def test_cleanup_archives_or_unlinks_unused_tag_only(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.tag_id == self.tag_unused)
        self.assertTrue(line)
        (wizard.line_ids - line).write({"selected": False})
        line.selected = True
        wizard.action_cleanup_selected()

        self.assertTrue(self.tag_used_task.exists())
        self.assertTrue(self.tag_used_project.exists())
        self.assertTrue(self.task.exists())
        self.assertTrue(self.project.exists())

        if "active" in self.Tag._fields:
            self.assertTrue(self.tag_unused.exists())
            self.assertFalse(self.tag_unused.active)
            log = self.Log.search(
                [
                    ("tag_id_original", "=", self.tag_unused.id),
                    ("action_taken", "=", "archived"),
                ],
                limit=1,
            )
            self.assertTrue(log)
        else:
            self.assertFalse(self.tag_unused.exists())
            log = self.Log.search(
                [
                    ("tag_id_original", "=", self.tag_unused.id),
                    ("action_taken", "=", "unlinked"),
                ],
                limit=1,
            )
            self.assertTrue(log)

    def test_cleanup_skips_tag_that_becomes_used(self):
        tag = self.Tag.create({"name": "Race Tag Test"})
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.tag_id == tag)
        self.assertTrue(line)

        # Simulate a race: tag becomes linked after preview scan.
        self.Task.create(
            {
                "name": "Race Task",
                "project_id": self.project.id,
                "tag_ids": [(6, 0, tag.ids)],
            }
        )

        (wizard.line_ids - line).write({"selected": False})
        line.selected = True
        wizard.action_cleanup_selected()

        self.assertTrue(tag.exists())
        if "active" in tag._fields:
            self.assertTrue(tag.active)
        skipped = self.Log.search(
            [
                ("tag_id_original", "=", tag.id),
                ("action_taken", "=", "skipped"),
            ],
            limit=1,
        )
        self.assertTrue(skipped)
