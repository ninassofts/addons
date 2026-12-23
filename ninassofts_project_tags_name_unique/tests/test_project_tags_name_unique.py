from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectTagsNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["project.tags"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Project Tag Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Project Tag Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Project Tag Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Project Tag Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "project tag case a"})
