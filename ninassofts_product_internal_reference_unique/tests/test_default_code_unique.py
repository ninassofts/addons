from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDefaultCodeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ProductTemplate = cls.env["product.template"]
        cls.ProductProduct = cls.env["product.product"]

    def test_create_unique_default_code_allowed(self):
        product = self.ProductTemplate.create(
            {
                "name": "Unique Product A",
                "type": "service",
                "default_code": "NS-UNIQ-001",
            }
        )
        self.assertEqual(product.default_code, "NS-UNIQ-001")

    def test_create_duplicate_default_code_blocked(self):
        self.ProductTemplate.create(
            {
                "name": "Unique Product B",
                "type": "service",
                "default_code": "NS-DUP-001",
            }
        )
        with self.assertRaises(ValidationError):
            self.ProductTemplate.create(
                {
                    "name": "Unique Product B2",
                    "type": "service",
                    "default_code": "NS-DUP-001",
                }
            )

    def test_empty_default_code_allowed(self):
        p1 = self.ProductTemplate.create(
            {
                "name": "No Ref 1",
                "type": "service",
                "default_code": False,
            }
        )
        p2 = self.ProductTemplate.create(
            {
                "name": "No Ref 2",
                "type": "service",
                "default_code": "",
            }
        )
        self.assertFalse(p1.default_code)
        self.assertFalse(p2.default_code)

    def test_trimmed_comparison_blocks_space_padded_duplicate(self):
        self.ProductTemplate.create(
            {
                "name": "Trim Base",
                "type": "service",
                "default_code": "NS-TRIM-001",
            }
        )
        with self.assertRaises(ValidationError):
            self.ProductTemplate.create(
                {
                    "name": "Trim Duplicate",
                    "type": "service",
                    "default_code": "  NS-TRIM-001  ",
                }
            )

    def test_write_duplicate_default_code_blocked(self):
        self.ProductTemplate.create(
            {
                "name": "Write Base",
                "type": "service",
                "default_code": "NS-WRITE-001",
            }
        )
        product = self.ProductTemplate.create(
            {
                "name": "Write Target",
                "type": "service",
                "default_code": "NS-WRITE-002",
            }
        )
        with self.assertRaises(ValidationError):
            product.write({"default_code": "NS-WRITE-001"})

    def test_write_clear_default_code_allowed(self):
        product = self.ProductTemplate.create(
            {
                "name": "Clear Ref",
                "type": "service",
                "default_code": "NS-CLEAR-001",
            }
        )
        product.write({"default_code": False})
        self.assertFalse(product.default_code)

    def test_case_sensitive_allows_different_case(self):
        """Comparison is exact (case-sensitive) on trimmed value, per V1 spec."""
        self.ProductTemplate.create(
            {
                "name": "Case Base",
                "type": "service",
                "default_code": "NS-CASE-001",
            }
        )
        other = self.ProductTemplate.create(
            {
                "name": "Case Different",
                "type": "service",
                "default_code": "ns-case-001",
            }
        )
        self.assertEqual(other.default_code, "ns-case-001")

    def test_duplicate_on_product_variant_blocked(self):
        """Defensive check on product.product model."""
        self.ProductProduct.create(
            {
                "name": "Variant A",
                "type": "service",
                "default_code": "NS-VAR-001",
            }
        )
        with self.assertRaises(ValidationError):
            self.ProductProduct.create(
                {
                    "name": "Variant B",
                    "type": "service",
                    "default_code": "NS-VAR-001",
                }
            )
