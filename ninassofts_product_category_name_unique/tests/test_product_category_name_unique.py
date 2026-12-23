from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductCategoryNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["product.category"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Category Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Category Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Category Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Category Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "category case a"})

    def test_empty_name_allowed(self):
        r = self.Model.create({"name": ""})
        self.assertTrue(r.id)
        r2 = self.Model.create({"name": "   "})
        self.assertTrue(r2.id)

    def test_duplicate_across_archived_blocked(self):
        archived = self.Model.create({"name": "Category Archived"})
        archived.action_archive()
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Category Archived"})
