from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductAttributeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attribute = cls.env["product.attribute"].with_context(active_test=False)

    def test_unique_name_ok(self):
        attribute = self.Attribute.create({"name": "Color NS124 A"})
        self.assertTrue(attribute.id)

    def test_duplicate_name_blocked(self):
        self.Attribute.create({"name": "Size NS124 B"})
        with self.assertRaises(UserError):
            self.Attribute.create({"name": "Size NS124 B"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Attribute.create({"name": "Material NS124 C"})
        with self.assertRaises(UserError):
            self.Attribute.create({"name": "material ns124 c"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Attribute.create({"name": "Brand NS124 D"})
        with self.assertRaises(UserError):
            self.Attribute.create({"name": "  Brand NS124 D  "})

    def test_duplicate_name_case_and_trim_blocked(self):
        self.Attribute.create({"name": "  Finish NS124 E  "})
        with self.assertRaises(UserError):
            self.Attribute.create({"name": "finish ns124 e"})

    def test_duplicate_on_write_blocked(self):
        self.Attribute.create({"name": "Pattern NS124 F"})
        attribute = self.Attribute.create({"name": "Pattern NS124 F2"})
        with self.assertRaises(UserError):
            attribute.write({"name": " pattern ns124 f "})

    def test_duplicate_across_archived_blocked(self):
        attribute = self.Attribute.create({"name": "Legacy NS124 G"})
        attribute.action_archive()
        self.assertFalse(attribute.active)
        with self.assertRaises(UserError):
            self.Attribute.create({"name": " legacy ns124 g "})
