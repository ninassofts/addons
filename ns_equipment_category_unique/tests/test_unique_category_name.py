from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUniqueEquipmentCategoryName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["maintenance.equipment.category"].with_context(
            tracking_disable=True
        )
        cls.company_a = cls.env["res.company"].create({"name": "Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})

    def test_create_unique_category_name_ok(self):
        cat = self.Category.create(
            {"name": "Compressors", "company_id": self.company_a.id}
        )
        self.assertTrue(cat.id)

    def test_duplicate_name_blocked(self):
        self.Category.create({"name": "Pumps", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Category.create({"name": "Pumps", "company_id": self.company_a.id})

    def test_duplicate_name_case_and_trim_blocked(self):
        self.Category.create({"name": "Generators", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Category.create({"name": "  generators  ", "company_id": self.company_a.id})

    def test_duplicate_on_write_blocked(self):
        self.Category.create({"name": "Boilers", "company_id": self.company_a.id})
        cat = self.Category.create({"name": "Boiler-2", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            cat.write({"name": " boilers "})

    def test_same_name_different_company_allowed(self):
        self.Category.create({"name": "Conveyors", "company_id": self.company_a.id})
        cat_b = self.Category.create(
            {"name": "Conveyors", "company_id": self.company_b.id}
        )
        self.assertTrue(cat_b.id)

    def test_same_name_no_company_blocked_when_duplicate_exists(self):
        # A shared (no-company) category must not duplicate an existing shared one.
        self.Category.create({"name": "SharedCat", "company_id": False})
        with self.assertRaises(UserError):
            self.Category.create({"name": " sharedcat ", "company_id": False})

    def test_company_specific_conflicts_with_shared_category(self):
        # Shared categories are visible to all companies; block company duplicates.
        self.Category.create({"name": "GlobalPump", "company_id": False})
        with self.assertRaises(UserError):
            self.Category.create({"name": "GlobalPump", "company_id": self.company_a.id})

    def test_shared_category_conflicts_with_company_specific(self):
        self.Category.create({"name": "LocalPump", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Category.create({"name": "localpump", "company_id": False})
