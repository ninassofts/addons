from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrmLostReasonNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["crm.lost.reason"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Lost Reason Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Lost Reason Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Lost Reason Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Lost Reason Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "lost reason case a"})
