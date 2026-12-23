from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrDepartureReasonNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["hr.departure.reason"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Departure Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Departure Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Departure Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Departure Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "departure case a"})
