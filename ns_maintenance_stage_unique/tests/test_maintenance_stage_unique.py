from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceStageUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Stage = cls.env["maintenance.stage"].with_context(active_test=False)

    def test_create_unique_stage_name_ok(self):
        stage = self.Stage.create({"name": "NS Unique Stage OK"})
        self.assertTrue(stage.id)

    def test_create_duplicate_stage_name_blocked(self):
        self.Stage.create({"name": "NS Duplicate Stage"})
        with self.assertRaises(UserError):
            self.Stage.create({"name": "NS Duplicate Stage"})

    def test_create_duplicate_stage_name_case_insensitive_trimmed_blocked(self):
        self.Stage.create({"name": "NS Trim Case Stage"})
        with self.assertRaises(UserError):
            self.Stage.create({"name": "  ns trim case stage  "})

    def test_write_duplicate_stage_name_blocked(self):
        self.Stage.create({"name": "NS Write Original"})
        stage = self.Stage.create({"name": "NS Write Other"})
        with self.assertRaises(UserError):
            stage.write({"name": "ns write original"})

    def test_empty_name_ignored_by_constraint(self):
        """Constraint ignores empty/whitespace names (no crash)."""
        # "   " is truthy for core required=True but stripped-empty for our constraint.
        # The constraint must not raise; it should ignore it.
        stage = self.Stage.create({"name": "   "})
        self.assertTrue(stage.id)

    def test_batch_create_duplicates_blocked(self):
        with self.assertRaises(UserError):
            self.Stage.create([
                {"name": "NS Batch Stage"},
                {"name": " ns batch stage "},
            ])
