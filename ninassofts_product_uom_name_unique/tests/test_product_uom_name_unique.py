from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductUomNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Uom = cls.env["product.uom"]
        cls.category = cls.env["uom.category"].create({"name": "Test Category"})

    def test_unique_name_ok(self):
        uom = self.Uom.create({"name": "Dozen", "category_id": self.category.id})
        self.assertTrue(uom.id)

    def test_duplicate_name_blocked(self):
        self.Uom.create({"name": "Gross", "category_id": self.category.id})
        with self.assertRaises(UserError):
            self.Uom.create({"name": "Gross", "category_id": self.category.id})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Uom.create({"name": "Piece", "category_id": self.category.id})
        with self.assertRaises(UserError):
            self.Uom.create({"name": "piece", "category_id": self.category.id})

    def test_duplicate_name_trimmed_blocked(self):
        self.Uom.create({"name": "Box", "category_id": self.category.id})
        with self.assertRaises(UserError):
            self.Uom.create({"name": "  Box  ", "category_id": self.category.id})

    def test_empty_name_ignored(self):
        # Empty names must not trigger the uniqueness constraint.
        uom = self.Uom.create({"name": False, "category_id": self.category.id})
        self.assertFalse(uom.name)

    def test_duplicate_across_archived_blocked(self):
        archived = self.Uom.create({"name": "Archived UoM", "category_id": self.category.id})
        archived.active = False
        with self.assertRaises(UserError):
            self.Uom.create({"name": "Archived UoM", "category_id": self.category.id})
