from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrWorkLocationNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["hr.work.location"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Work Location Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Work Location Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Work Location Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Work Location Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "work location case a"})
