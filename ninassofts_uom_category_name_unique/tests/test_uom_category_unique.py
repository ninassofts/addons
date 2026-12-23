from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUomCategoryUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["uom.category"].with_context(active_test=False)

    def test_unique_name_allowed(self):
        category = self.env["uom.category"].create({"name": "NS Test Unique Category"})
        self.assertTrue(category.id)

    def test_duplicate_name_blocked(self):
        self.env["uom.category"].create({"name": "NS Test Duplicate Category"})
        with self.assertRaises(UserError):
            self.env["uom.category"].create({"name": "NS Test Duplicate Category"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.env["uom.category"].create({"name": "NS Test Case Category"})
        with self.assertRaises(UserError):
            self.env["uom.category"].create({"name": "ns test case category"})

    def test_duplicate_name_trimmed_blocked(self):
        self.env["uom.category"].create({"name": "NS Test Trim Category"})
        with self.assertRaises(UserError):
            self.env["uom.category"].create({"name": "  NS Test Trim Category  "})

    def test_duplicate_name_detected_across_archived(self):
        category = self.env["uom.category"].create({"name": "NS Test Archived Category"})
        if "active" in category._fields:
            category.write({"active": False})
            with self.assertRaises(UserError):
                self.env["uom.category"].create({"name": "ns test archived category"})
        else:
            # No active field on this version: ensure constraint still works normally.
            with self.assertRaises(UserError):
                self.env["uom.category"].create({"name": "ns test archived category"})

    def test_rename_to_duplicate_blocked(self):
        self.env["uom.category"].create({"name": "NS Test Rename A"})
        category = self.env["uom.category"].create({"name": "NS Test Rename B"})
        with self.assertRaises(UserError):
            category.write({"name": "ns test rename a"})
