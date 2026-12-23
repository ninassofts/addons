from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockStorageCategoryNameUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.StorageCategory = cls.env["stock.storage.category"]

    def test_create_unique_name_ok(self):
        category = self.StorageCategory.create({"name": "Zone A"})
        self.assertTrue(category.id)

    def test_create_duplicate_name_blocked(self):
        self.StorageCategory.create({"name": "Zone B"})
        with self.assertRaises(UserError):
            self.StorageCategory.create({"name": "Zone B"})

    def test_create_duplicate_name_case_insensitive_trimmed_blocked(self):
        self.StorageCategory.create({"name": "Zone C"})
        with self.assertRaises(UserError):
            self.StorageCategory.create({"name": "  zone c  "})

    def test_write_duplicate_name_blocked(self):
        self.StorageCategory.create({"name": "Zone D"})
        category = self.StorageCategory.create({"name": "Zone E"})
        with self.assertRaises(UserError):
            category.write({"name": "ZONE D"})

    def test_different_names_allowed(self):
        first = self.StorageCategory.create({"name": "Zone F"})
        second = self.StorageCategory.create({"name": "Zone G"})
        self.assertNotEqual(first.id, second.id)

    def test_archived_duplicate_blocked(self):
        category = self.StorageCategory.create({"name": "Zone H"})
        category.write({"active": False})
        with self.assertRaises(UserError):
            self.StorageCategory.create({"name": "zone h"})
