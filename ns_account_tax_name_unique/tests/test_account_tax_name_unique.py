from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountTaxNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "NS Tax Company B"})
        cls.Tax = cls.env["account.tax"]

    def _create_tax(self, name, company=None, **vals):
        company = company or self.company_a
        payload = {
            "name": name,
            "amount": 10,
            "type_tax_use": "sale",
        }
        payload.update(vals)
        return self.Tax.with_company(company).create(payload)

    def test_unique_name_same_company_allowed(self):
        tax = self._create_tax("NS VAT 10")
        self.assertTrue(tax.id)
        tax2 = self._create_tax("NS VAT 20")
        self.assertTrue(tax2.id)

    def test_duplicate_name_same_company_blocked(self):
        self._create_tax("NS Duplicate VAT")
        with self.assertRaises(ValidationError):
            self._create_tax("NS Duplicate VAT")

    def test_duplicate_name_case_and_trim_blocked(self):
        self._create_tax("NS Trim VAT")
        with self.assertRaises(ValidationError):
            self._create_tax("  ns trim vat  ")

    def test_same_name_different_company_allowed(self):
        self._create_tax("NS Shared Name", company=self.company_a)
        tax_b = self._create_tax("NS Shared Name", company=self.company_b)
        self.assertTrue(tax_b.id)
        self.assertEqual(tax_b.company_id, self.company_b)
        self.assertNotEqual(tax_b.company_id, self.company_a)

    def test_duplicate_against_archived_tax_blocked(self):
        archived = self._create_tax("NS Archived VAT")
        archived.active = False
        with self.assertRaises(ValidationError):
            self._create_tax("ns archived vat")

    def test_rename_to_duplicate_blocked(self):
        self._create_tax("NS Rename A")
        tax = self._create_tax("NS Rename B")
        with self.assertRaises(ValidationError):
            tax.write({"name": "  NS RENAME A "})
