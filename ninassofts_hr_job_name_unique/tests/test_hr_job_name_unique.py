from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrJobNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Job = cls.env["hr.job"]

    def test_unique_name_ok(self):
        job = self.Job.create({"name": "Software Engineer"})
        self.assertTrue(job.id)

    def test_duplicate_name_blocked(self):
        self.Job.create({"name": "Sales Manager"})
        with self.assertRaises(UserError):
            self.Job.create({"name": "Sales Manager"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Job.create({"name": "HR Officer"})
        with self.assertRaises(UserError):
            self.Job.create({"name": "hr officer"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Job.create({"name": "Accountant"})
        with self.assertRaises(UserError):
            self.Job.create({"name": "  Accountant  "})

    def test_empty_name_ignored(self):
        # Empty names must not trigger the uniqueness constraint.
        job = self.Job.create({"name": False})
        self.assertFalse(job.name)

    def test_duplicate_across_archived_blocked(self):
        archived = self.Job.create({"name": "Archived Position"})
        archived.active = False
        with self.assertRaises(UserError):
            self.Job.create({"name": "Archived Position"})
