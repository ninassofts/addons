from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceTeamUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Team = cls.env["maintenance.team"].with_context(active_test=False)
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B Test"})

    def test_unique_name_allowed(self):
        team = self.Team.create({"name": "Electrical Team", "company_id": self.company_a.id})
        self.assertTrue(team)

    def test_duplicate_name_blocked_same_company(self):
        self.Team.create({"name": "Mechanics", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Team.create({"name": "Mechanics", "company_id": self.company_a.id})

    def test_duplicate_name_blocked_case_insensitive_trimmed(self):
        self.Team.create({"name": "HVAC", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.Team.create({"name": "  hvac  ", "company_id": self.company_a.id})

    def test_duplicate_name_allowed_different_companies(self):
        self.Team.create({"name": "IT Support", "company_id": self.company_a.id})
        team_b = self.Team.create({"name": "IT Support", "company_id": self.company_b.id})
        self.assertTrue(team_b)

    def test_duplicate_name_blocked_when_both_without_company(self):
        self.Team.create({"name": "General", "company_id": False})
        with self.assertRaises(UserError):
            self.Team.create({"name": "general", "company_id": False})

    def test_duplicate_name_blocked_when_one_without_company(self):
        # A global (no-company) team conflicts with a company-scoped team of same name.
        self.Team.create({"name": "Shared Team", "company_id": False})
        with self.assertRaises(UserError):
            self.Team.create({"name": "Shared Team", "company_id": self.company_a.id})

    def test_duplicate_name_blocked_against_archived_team(self):
        archived = self.Team.create({"name": "Old Team", "company_id": self.company_a.id})
        archived.write({"active": False})
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.Team.create({"name": "old team", "company_id": self.company_a.id})

    def test_rename_to_duplicate_blocked(self):
        self.Team.create({"name": "Alpha", "company_id": self.company_a.id})
        team = self.Team.create({"name": "Beta", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            team.write({"name": " alpha "})
