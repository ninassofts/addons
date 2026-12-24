from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPaymentTermUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "NS Test Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "NS Test Company B"})

    def _create_term(self, name, company=False, **vals):
        payload = {
            "name": name,
            "company_id": company.id if company else False,
        }
        payload.update(vals)
        return self.env["account.payment.term"].create(payload)

    def test_unique_name_same_company_allowed(self):
        self._create_term("NS 30 Days A", company=self.company_a)
        term = self._create_term("NS 45 Days A", company=self.company_a)
        self.assertTrue(term)

    def test_duplicate_name_same_company_blocked(self):
        self._create_term("NS Immediate A", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_term("NS Immediate A", company=self.company_a)

    def test_duplicate_name_case_and_trim_blocked(self):
        self._create_term("NS Net 30 A", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_term("  ns net 30 a  ", company=self.company_a)

    def test_same_name_different_companies_allowed(self):
        self._create_term("NS Shared Name", company=self.company_a)
        term = self._create_term("NS Shared Name", company=self.company_b)
        self.assertTrue(term)

    def test_duplicate_name_both_without_company_blocked(self):
        self._create_term("NS Global Term")
        with self.assertRaises(UserError):
            self._create_term("ns global term")

    def test_duplicate_archived_term_blocked_defensively(self):
        term = self._create_term("NS Archived Term", company=self.company_a)
        term.active = False
        with self.assertRaises(UserError):
            self._create_term("NS Archived Term", company=self.company_a)

    def test_write_to_duplicate_blocked(self):
        self._create_term("NS First", company=self.company_a)
        term = self._create_term("NS Second", company=self.company_a)
        with self.assertRaises(UserError):
            term.write({"name": " ns first "})
