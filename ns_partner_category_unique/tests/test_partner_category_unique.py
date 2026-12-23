from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerCategoryUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["res.partner.category"].with_context(active_test=False)

    def test_create_unique_name_ok(self):
        tag = self.Category.create({"name": "VIP Customer"})
        self.assertTrue(tag.id)

    def test_create_exact_duplicate_blocked(self):
        self.Category.create({"name": "Prospect"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "Prospect"})

    def test_create_case_insensitive_duplicate_blocked(self):
        self.Category.create({"name": "Reseller"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "reseller"})

    def test_create_trimmed_duplicate_blocked(self):
        self.Category.create({"name": "Key Account"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "  Key Account  "})

    def test_create_case_and_trim_duplicate_blocked(self):
        self.Category.create({"name": "Partner Gold"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "  partner gold  "})

    def test_write_to_duplicate_blocked(self):
        self.Category.create({"name": "Supplier"})
        tag = self.Category.create({"name": "Vendor"})
        with self.assertRaises(UserError):
            tag.write({"name": " supplier "})

    def test_rename_to_unique_ok(self):
        tag = self.Category.create({"name": "Old Name"})
        tag.write({"name": "New Unique Name"})
        self.assertEqual(tag.name, "New Unique Name")

    def test_duplicate_against_archived_blocked(self):
        archived = self.Category.create({"name": "Archived Tag", "active": False})
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.Category.create({"name": "archived tag"})

    def test_duplicate_against_stored_spaced_name_blocked(self):
        # Existing value may contain spaces; comparison must be trimmed on both sides.
        self.Category.create({"name": "  VIP  "})
        with self.assertRaises(UserError):
            self.Category.create({"name": "VIP"})
