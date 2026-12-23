from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmMediumNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["utm.medium"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Medium Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Medium Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Medium Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Medium Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "medium case a"})
