from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountGroupUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.AccountGroup = cls.env["account.group"].with_context(active_test=False)

    def _create_group(self, name, company=None, **vals):
        payload = {
            "name": name,
            "company_id": (company or self.company).id,
        }
        payload.update(vals)
        return self.AccountGroup.create(payload)

    def test_create_unique_name_ok(self):
        group = self._create_group("Operating Expenses")
        self.assertTrue(group.id)

    def test_create_duplicate_name_blocked_case_insensitive_trimmed(self):
        self._create_group("Current Assets")
        with self.assertRaises(UserError):
            self._create_group("  current   assets  ")

    def test_write_duplicate_name_blocked(self):
        self._create_group("Liabilities")
        group = self._create_group("Equity")
        with self.assertRaises(UserError):
            group.write({"name": " liabilities "})

    def test_duplicate_name_allowed_in_other_company(self):
        company_b = self.env["res.company"].create({"name": "NS Test Company B"})
        self._create_group("Cash", company=self.company)
        group_b = self._create_group("cash", company=company_b)
        self.assertTrue(group_b.id)
        self.assertEqual(group_b.company_id, company_b)
