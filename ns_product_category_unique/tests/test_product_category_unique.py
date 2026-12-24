from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductCategoryUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["product.category"]
        cls.parent_a = cls.Category.create({"name": "NS Test Parent A"})
        cls.parent_b = cls.Category.create({"name": "NS Test Parent B"})

    def test_unique_name_same_parent_allowed(self):
        category = self.Category.create({
            "name": "NS Unique Lamps",
            "parent_id": self.parent_a.id,
        })
        self.assertTrue(category.id)

    def test_duplicate_same_parent_blocked(self):
        self.Category.create({
            "name": "NS Chairs",
            "parent_id": self.parent_a.id,
        })
        with self.assertRaises(UserError):
            self.Category.create({
                "name": "NS Chairs",
                "parent_id": self.parent_a.id,
            })

    def test_duplicate_case_trim_blocked(self):
        self.Category.create({
            "name": "NS Tables",
            "parent_id": self.parent_a.id,
        })
        with self.assertRaises(UserError):
            self.Category.create({
                "name": "  ns tables  ",
                "parent_id": self.parent_a.id,
            })

    def test_same_name_different_parent_allowed(self):
        self.Category.create({
            "name": "NS Shared Name",
            "parent_id": self.parent_a.id,
        })
        category_b = self.Category.create({
            "name": "NS Shared Name",
            "parent_id": self.parent_b.id,
        })
        self.assertTrue(category_b.id)

    def test_duplicate_root_blocked(self):
        name = "NS Root Category Unique Test"
        self.Category.create({"name": name})
        with self.assertRaises(UserError):
            self.Category.create({"name": name.casefold()})

    def test_rename_to_duplicate_blocked(self):
        self.Category.create({
            "name": "NS One",
            "parent_id": self.parent_a.id,
        })
        category = self.Category.create({
            "name": "NS Two",
            "parent_id": self.parent_a.id,
        })
        with self.assertRaises(UserError):
            category.write({"name": "  NS ONE  "})
