from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEquipmentCategoryUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["maintenance.equipment.category"]
        cls.company = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})

    def test_unique_name_ok(self):
        rec = self.Category.create({"name": "HVAC", "company_id": self.company.id})
        self.assertTrue(rec)

    def test_duplicate_same_company_blocked(self):
        self.Category.create({"name": "Pumps", "company_id": self.company.id})
        with self.assertRaises(UserError):
            self.Category.create({"name": " pumps ", "company_id": self.company.id})

    def test_same_name_other_company_allowed(self):
        self.Category.create({"name": "Compressors", "company_id": self.company.id})
        rec = self.Category.create({"name": "Compressors", "company_id": self.company_b.id})
        self.assertTrue(rec)

    def test_rename_to_duplicate_blocked(self):
        self.Category.create({"name": "Electrical", "company_id": self.company.id})
        rec = self.Category.create({"name": "Mechanical", "company_id": self.company.id})
        with self.assertRaises(UserError):
            rec.write({"name": "ELECTRICAL"})
