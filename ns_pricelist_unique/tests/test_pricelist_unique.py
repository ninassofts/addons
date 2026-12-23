from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPricelistUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "NS Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "NS Company B"})
        cls.Pricelist = cls.env["product.pricelist"]

    def test_unique_name_allowed(self):
        pricelist = self.Pricelist.create(
            {"name": "NS Unique Retail", "company_id": self.company_a.id}
        )
        self.assertTrue(pricelist)

    def test_duplicate_name_blocked_same_company(self):
        self.Pricelist.create({"name": "NS Wholesale", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Pricelist.create(
                {"name": "NS Wholesale", "company_id": self.company_a.id}
            )

    def test_duplicate_name_blocked_case_and_trim(self):
        self.Pricelist.create({"name": "NS Public Price", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Pricelist.create(
                {"name": "  ns public price  ", "company_id": self.company_a.id}
            )

    def test_same_name_allowed_different_companies(self):
        self.Pricelist.create({"name": "NS Shared Name", "company_id": self.company_a.id})
        other = self.Pricelist.create(
            {"name": "NS Shared Name", "company_id": self.company_b.id}
        )
        self.assertTrue(other)

    def test_rename_to_duplicate_blocked(self):
        self.Pricelist.create({"name": "NS First", "company_id": self.company_a.id})
        second = self.Pricelist.create(
            {"name": "NS Second", "company_id": self.company_a.id}
        )
        with self.assertRaises(UserError):
            second.write({"name": "NS First"})

    def test_duplicate_blocked_when_both_company_false(self):
        self.Pricelist.create({"name": "NS Global", "company_id": False})
        with self.assertRaises(UserError):
            self.Pricelist.create({"name": "ns global", "company_id": False})

    def test_same_name_allowed_company_vs_shared(self):
        # Spec: blocked only when same company or both company_id False.
        # A company-specific and a shared (company_id False) pricelist may coexist.
        self.Pricelist.create({"name": "NS Mixed Scope", "company_id": False})
        company_scoped = self.Pricelist.create(
            {"name": "NS Mixed Scope", "company_id": self.company_a.id}
        )
        self.assertTrue(company_scoped)

    def test_duplicate_blocked_against_archived(self):
        archived = self.Pricelist.create(
            {"name": "NS Archived", "company_id": self.company_a.id}
        )
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self.Pricelist.create({"name": "NS Archived", "company_id": self.company_a.id})
