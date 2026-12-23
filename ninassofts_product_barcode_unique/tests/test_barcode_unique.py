from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductBarcodeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Product = cls.env["product.product"]
        cls.Template = cls.env["product.template"]

    def test_unique_barcode_allowed(self):
        p1 = self.Product.create({"name": "NS Test A", "barcode": "NS-UNIQ-001"})
        p2 = self.Product.create({"name": "NS Test B", "barcode": "NS-UNIQ-002"})
        self.assertEqual(p1.barcode, "NS-UNIQ-001")
        self.assertEqual(p2.barcode, "NS-UNIQ-002")

    def test_duplicate_barcode_blocked_on_create(self):
        self.Product.create({"name": "NS Test C", "barcode": "NS-DUP-001"})
        with self.assertRaises(UserError):
            self.Product.create({"name": "NS Test D", "barcode": "NS-DUP-001"})

    def test_duplicate_barcode_blocked_on_write(self):
        self.Product.create({"name": "NS Test E", "barcode": "NS-DUP-002"})
        p2 = self.Product.create({"name": "NS Test F", "barcode": "NS-DUP-003"})
        with self.assertRaises(UserError):
            p2.write({"barcode": "NS-DUP-002"})

    def test_empty_barcode_allowed(self):
        p1 = self.Product.create({"name": "NS Test G", "barcode": False})
        p2 = self.Product.create({"name": "NS Test H", "barcode": False})
        p3 = self.Product.create({"name": "NS Test I", "barcode": ""})
        self.assertFalse(p1.barcode)
        self.assertFalse(p2.barcode)
        self.assertIn(p3.barcode, (False, ""))

    def test_trimmed_match_blocked(self):
        self.Product.create({"name": "NS Test J", "barcode": "NS-TRIM-001"})
        with self.assertRaises(UserError):
            self.Product.create({"name": "NS Test K", "barcode": " NS-TRIM-001 "})

    def test_spaces_only_barcode_allowed(self):
        p1 = self.Product.create({"name": "NS Test L", "barcode": "   "})
        p2 = self.Product.create({"name": "NS Test M", "barcode": "   "})
        # Spaces-only is treated as empty by the constraint (no duplicate error).
        self.assertTrue(p1)
        self.assertTrue(p2)

    def test_duplicate_on_template_barcode_blocked(self):
        self.Template.create({"name": "NS Test T1", "barcode": "NS-TPL-001"})
        with self.assertRaises(UserError):
            self.Template.create({"name": "NS Test T2", "barcode": "NS-TPL-001"})
