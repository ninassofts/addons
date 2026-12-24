from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockStorageCategoryUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})
        cls.StorageCategory = cls.env["stock.storage.category"]

    def test_unique_name_same_company_allowed(self):
        self.StorageCategory.create({
            "name": "Pallet A",
            "company_id": self.company_a.id,
        })
        other = self.StorageCategory.create({
            "name": "Pallet B",
            "company_id": self.company_a.id,
        })
        self.assertTrue(other.id)

    def test_duplicate_name_same_company_blocked(self):
        self.StorageCategory.create({
            "name": "Pallet A",
            "company_id": self.company_a.id,
        })
        with self.assertRaises(UserError):
            self.StorageCategory.create({
                "name": "Pallet A",
                "company_id": self.company_a.id,
            })

    def test_duplicate_name_case_insensitive_trim_blocked(self):
        self.StorageCategory.create({
            "name": "Pallet A",
            "company_id": self.company_a.id,
        })
        with self.assertRaises(UserError):
            self.StorageCategory.create({
                "name": "  pallet a  ",
                "company_id": self.company_a.id,
            })

    def test_rename_to_duplicate_blocked(self):
        self.StorageCategory.create({
            "name": "Zone A",
            "company_id": self.company_a.id,
        })
        category = self.StorageCategory.create({
            "name": "Zone B",
            "company_id": self.company_a.id,
        })
        with self.assertRaises(UserError):
            category.write({"name": " zone a "})

    def test_same_name_different_company_allowed(self):
        self.StorageCategory.create({
            "name": "Shared Name",
            "company_id": self.company_a.id,
        })
        other = self.StorageCategory.create({
            "name": "Shared Name",
            "company_id": self.company_b.id,
        })
        self.assertTrue(other.id)

    def test_duplicate_name_no_company_blocked(self):
        self.StorageCategory.create({
            "name": "Global Category",
            "company_id": False,
        })
        with self.assertRaises(UserError):
            self.StorageCategory.create({
                "name": " global category ",
                "company_id": False,
            })

    def test_same_name_company_and_no_company_allowed(self):
        self.StorageCategory.create({
            "name": "Mixed Scope",
            "company_id": False,
        })
        other = self.StorageCategory.create({
            "name": "Mixed Scope",
            "company_id": self.company_a.id,
        })
        self.assertTrue(other.id)
