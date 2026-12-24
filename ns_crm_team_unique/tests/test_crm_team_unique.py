from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrmTeamUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.CrmTeam = cls.env["crm.team"].with_context(active_test=False)
        cls.company_a = cls.env["res.company"].create({"name": "NS Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "NS Company B"})

    def _create_team(self, name, company=False, active=True):
        vals = {"name": name, "active": active}
        # crm.team.company_id exists in Odoo 18 (and 16-20); scope by company when provided.
        if "company_id" in self.CrmTeam._fields:
            vals["company_id"] = company.id if company else False
        return self.CrmTeam.create(vals)

    def test_unique_name_allowed(self):
        team = self._create_team("NS Unique Alpha 129", company=self.company_a)
        self.assertTrue(team.id)

    def test_duplicate_name_blocked_same_company(self):
        self._create_team("NS Sales 129", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_team("NS Sales 129", company=self.company_a)

    def test_duplicate_name_blocked_case_insensitive_trimmed(self):
        self._create_team("  NS Sales Trim 129  ", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_team("ns sales trim 129", company=self.company_a)

    def test_duplicate_name_blocked_across_archived(self):
        self._create_team("NS Archived 129", company=self.company_a, active=False)
        with self.assertRaises(UserError):
            self._create_team("ns archived 129", company=self.company_a)

    def test_same_name_allowed_in_different_companies(self):
        team_a = self._create_team("NS Shared Name 129", company=self.company_a)
        team_b = self._create_team("NS Shared Name 129", company=self.company_b)
        self.assertNotEqual(team_a.id, team_b.id)
        self.assertNotEqual(team_a.company_id, team_b.company_id)

    def test_duplicate_blocked_when_both_without_company(self):
        self._create_team("NS Global 129", company=False)
        with self.assertRaises(UserError):
            self._create_team("  ns global 129 ", company=False)

    def test_duplicate_blocked_between_global_and_company_team(self):
        # A global (no company) team conflicts with a company-specific one.
        self._create_team("NS Mixed Scope 129", company=False)
        with self.assertRaises(UserError):
            self._create_team("NS Mixed Scope 129", company=self.company_a)

    def test_rename_to_duplicate_blocked(self):
        self._create_team("NS Rename Source 129", company=self.company_a)
        team = self._create_team("NS Rename Target 129", company=self.company_a)
        with self.assertRaises(UserError):
            team.write({"name": "ns rename source 129"})
