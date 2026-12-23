from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductPricelistNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["product.pricelist"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Pricelist Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Pricelist Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Pricelist Dup A"})
