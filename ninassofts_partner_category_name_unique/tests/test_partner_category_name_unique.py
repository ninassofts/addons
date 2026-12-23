from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerCategoryNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["res.partner.category"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Partner Tag Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Partner Tag Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Partner Tag Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Partner Tag Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "partner tag case a"})
