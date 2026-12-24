from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWorkcenterUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "WC Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "WC Company B"})

    def _create_workcenter(self, name, company=None, **vals):
        payload = {"name": name}
        if company is not None:
            payload["company_id"] = company.id if company else False
        payload.update(vals)
        return self.env["mrp.workcenter"].create(payload)

    def test_unique_name_allowed(self):
        workcenter = self._create_workcenter("Assembly Line 1", company=self.company_a)
        self.assertTrue(workcenter)

    def test_duplicate_name_blocked_same_company(self):
        self._create_workcenter("Assembly Line 2", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_workcenter("Assembly Line 2", company=self.company_a)

    def test_duplicate_name_case_insensitive_trimmed_blocked(self):
        self._create_workcenter("  Welding  ", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_workcenter("welding", company=self.company_a)

    def test_duplicate_name_across_archived_blocked(self):
        workcenter = self._create_workcenter("Packaging", company=self.company_a)
        workcenter.action_archive()
        with self.assertRaises(UserError):
            self._create_workcenter(" packaging ", company=self.company_a)

    def test_same_name_allowed_different_companies(self):
        self._create_workcenter("Cutting", company=self.company_a)
        workcenter_b = self._create_workcenter("Cutting", company=self.company_b)
        self.assertTrue(workcenter_b)

    def test_same_name_blocked_when_both_without_company(self):
        self._create_workcenter("Shared Global", company=False)
        with self.assertRaises(UserError):
            self._create_workcenter(" shared global ", company=False)

    def test_same_name_allowed_company_vs_no_company(self):
        self._create_workcenter("Mixed Scope", company=self.company_a)
        workcenter_global = self._create_workcenter("Mixed Scope", company=False)
        self.assertTrue(workcenter_global)
