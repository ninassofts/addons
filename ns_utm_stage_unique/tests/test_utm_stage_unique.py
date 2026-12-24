# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmStageUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Stage = cls.env["utm.stage"].with_context(active_test=False)

    def test_create_unique_stage_name_ok(self):
        stage = self.Stage.create({"name": "Unique Stage NS 001"})
        self.assertTrue(stage.id)

    def test_create_duplicate_stage_name_blocked(self):
        self.Stage.create({"name": "Duplicate Stage NS 002"})
        with self.assertRaises(UserError):
            self.Stage.create({"name": "Duplicate Stage NS 002"})

    def test_create_duplicate_case_insensitive_blocked(self):
        self.Stage.create({"name": "Case Stage NS 003"})
        with self.assertRaises(UserError):
            self.Stage.create({"name": "case stage ns 003"})

    def test_create_duplicate_trimmed_blocked(self):
        self.Stage.create({"name": "Trim Stage NS 004"})
        with self.assertRaises(UserError):
            self.Stage.create({"name": "  Trim Stage NS 004  "})

    def test_rename_to_duplicate_blocked(self):
        self.Stage.create({"name": "Rename A NS 005"})
        stage_b = self.Stage.create({"name": "Rename B NS 005"})
        with self.assertRaises(UserError):
            stage_b.write({"name": "rename a ns 005"})

    def test_empty_name_ignored_by_constraint(self):
        # Constraint must ignore empty/whitespace-only values defensively.
        # We call the constraint directly on an in-memory record to avoid
        # coupling to required-field ORM behavior.
        stage = self.Stage.new({"name": "   "})
        stage._check_unique_stage_name()
