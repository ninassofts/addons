from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPublicCategoryUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["product.public.category"].with_context(active_test=False)

    def test_unique_name_same_parent_ok(self):
        self.Category.create({"name": "Chairs"})
        cat = self.Category.create({"name": "Tables"})
        self.assertTrue(cat.id)

    def test_duplicate_name_same_parent_blocked(self):
        self.Category.create({"name": "Chairs"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "Chairs"})

    def test_duplicate_name_case_insensitive_trimmed_blocked(self):
        self.Category.create({"name": "  Chairs  "})
        with self.assertRaises(UserError):
            self.Category.create({"name": "chairs"})

    def test_same_name_different_parent_allowed(self):
        parent_a = self.Category.create({"name": "Indoor"})
        parent_b = self.Category.create({"name": "Outdoor"})
        cat_a = self.Category.create({"name": "Seats", "parent_id": parent_a.id})
        cat_b = self.Category.create({"name": "Seats", "parent_id": parent_b.id})
        self.assertTrue(cat_a.id)
        self.assertTrue(cat_b.id)
        self.assertNotEqual(cat_a.parent_id, cat_b.parent_id)

    def test_duplicate_name_same_parent_under_parent_blocked(self):
        parent = self.Category.create({"name": "Indoor"})
        self.Category.create({"name": "Seats", "parent_id": parent.id})
        with self.assertRaises(UserError):
            self.Category.create({"name": " seats ", "parent_id": parent.id})

    def test_duplicate_root_vs_child_allowed(self):
        parent = self.Category.create({"name": "Indoor"})
        child = self.Category.create({"name": "Indoor", "parent_id": parent.id})
        self.assertTrue(child.id)
        self.assertEqual(child.parent_id, parent)

    def test_write_rename_to_duplicate_blocked(self):
        self.Category.create({"name": "Chairs"})
        cat = self.Category.create({"name": "Tables"})
        with self.assertRaises(UserError):
            cat.write({"name": "chairs"})

    def test_rename_to_unique_allowed(self):
        self.Category.create({"name": "Chairs"})
        cat = self.Category.create({"name": "Tables"})
        cat.write({"name": "Desks"})
        self.assertEqual(cat.name, "Desks")
