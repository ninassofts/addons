from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResourceResourceUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Resource = cls.env["resource.resource"]
        cls.company = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})

    def test_unique_name_ok(self):
        rec = self.Resource.create({"name": "Line 1", "company_id": self.company.id})
        self.assertTrue(rec)

    def test_duplicate_same_company_blocked(self):
        self.Resource.create({"name": "Machine A", "company_id": self.company.id})
        with self.assertRaises(UserError):
            self.Resource.create({"name": " machine a ", "company_id": self.company.id})

    def test_same_name_other_company_allowed(self):
        self.Resource.create({"name": "Robot 1", "company_id": self.company.id})
        rec = self.Resource.create({"name": "Robot 1", "company_id": self.company_b.id})
        self.assertTrue(rec)

    def test_rename_to_duplicate_blocked(self):
        self.Resource.create({"name": "Technician 1", "company_id": self.company.id})
        rec = self.Resource.create({"name": "Technician 2", "company_id": self.company.id})
        with self.assertRaises(UserError):
            rec.write({"name": "technician 1"})
