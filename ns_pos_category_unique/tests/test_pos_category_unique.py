from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPosCategoryUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.PosCategory = cls.env["pos.category"]

    def test_unique_name_same_parent_allowed_when_different(self):
        self.PosCategory.create({"name": "NSU Drinks"})
        other = self.PosCategory.create({"name": "NSU Food"})
        self.assertTrue(other.id)

    def test_duplicate_name_same_root_blocked(self):
        self.PosCategory.create({"name": "NSU Root Dup"})
        with self.assertRaises(UserError):
            self.PosCategory.create({"name": "NSU Root Dup"})

    def test_duplicate_name_case_insensitive_trimmed_blocked(self):
        self.PosCategory.create({"name": "NSU Trim Case"})
        with self.assertRaises(UserError):
            self.PosCategory.create({"name": "  nsu trim case  "})

    def test_same_name_different_parent_allowed(self):
        parent_a = self.PosCategory.create({"name": "NSU Parent A"})
        parent_b = self.PosCategory.create({"name": "NSU Parent B"})
        child_a = self.PosCategory.create({"name": "NSU Specials", "parent_id": parent_a.id})
        child_b = self.PosCategory.create({"name": "nsu specials", "parent_id": parent_b.id})
        self.assertTrue(child_a.id)
        self.assertTrue(child_b.id)
        self.assertNotEqual(child_a.parent_id, child_b.parent_id)

    def test_duplicate_name_same_parent_blocked(self):
        parent = self.PosCategory.create({"name": "NSU Parent C"})
        self.PosCategory.create({"name": "NSU Soft", "parent_id": parent.id})
        with self.assertRaises(UserError):
            self.PosCategory.create({"name": " nsu soft ", "parent_id": parent.id})

    def test_duplicate_against_archived_category_blocked(self):
        archived = self.PosCategory.create({"name": "NSU Seasonal"})
        # pos.category has no native 'active' field in Odoo 18; this test is
        # defensive only if the field exists in customizations/future versions.
        if "active" in self.PosCategory._fields:
            archived.active = False
            with self.assertRaises(UserError):
                self.PosCategory.create({"name": "nsu seasonal"})
        else:
            # No active field on base pos.category: ensure constraint still
            # blocks duplicates against visible records.
            with self.assertRaises(UserError):
                self.PosCategory.create({"name": "nsu seasonal"})

    def test_rename_to_duplicate_blocked(self):
        self.PosCategory.create({"name": "NSU Snacks"})
        cat = self.PosCategory.create({"name": "NSU Sodas"})
        with self.assertRaises(UserError):
            cat.write({"name": "nsu snacks"})
