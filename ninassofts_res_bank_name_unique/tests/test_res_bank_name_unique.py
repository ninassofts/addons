from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResBankNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["res.bank"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Bank Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Bank Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Bank Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Bank Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "bank case a"})
