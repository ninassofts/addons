from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountTaxGroupUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "TG Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "TG Company B"})
        cls.TaxGroup = cls.env["account.tax.group"]

    def _create_group(self, name, company):
        return self.TaxGroup.create({"name": name, "company_id": company.id})

    def test_unique_name_same_company_allowed_when_different(self):
        group = self._create_group("VAT 20", self.company_a)
        other = self._create_group("VAT 10", self.company_a)
        self.assertTrue(group)
        self.assertTrue(other)

    def test_duplicate_name_same_company_blocked(self):
        self._create_group("VAT 20", self.company_a)
        with self.assertRaises(UserError):
            self._create_group("VAT 20", self.company_a)

    def test_duplicate_name_case_insensitive_and_trim_blocked(self):
        self._create_group("VAT 20", self.company_a)
        with self.assertRaises(UserError):
            self._create_group("  vat 20  ", self.company_a)

    def test_duplicate_on_write_blocked(self):
        self._create_group("VAT 20", self.company_a)
        group = self._create_group("VAT 10", self.company_a)
        with self.assertRaises(UserError):
            group.write({"name": " vat 20 "})

    def test_same_name_different_company_allowed(self):
        group_a = self._create_group("VAT 20", self.company_a)
        group_b = self._create_group("VAT 20", self.company_b)
        self.assertEqual(group_a.name, "VAT 20")
        self.assertEqual(group_b.name, "VAT 20")
