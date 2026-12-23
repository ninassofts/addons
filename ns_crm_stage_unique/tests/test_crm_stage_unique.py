from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrmStageNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team_a = cls.env["crm.team"].create({"name": "NS Test Team A"})
        cls.team_b = cls.env["crm.team"].create({"name": "NS Test Team B"})

    def test_unique_name_same_team_allowed(self):
        self.env["crm.stage"].create({"name": "NS Prospect A1", "team_id": self.team_a.id})
        stage = self.env["crm.stage"].create(
            {"name": "NS Qualification A1", "team_id": self.team_a.id}
        )
        self.assertTrue(stage.id)

    def test_duplicate_name_same_team_blocked(self):
        self.env["crm.stage"].create({"name": "NS Won A2", "team_id": self.team_a.id})
        with self.assertRaises(UserError):
            self.env["crm.stage"].create({"name": "NS Won A2", "team_id": self.team_a.id})

    def test_duplicate_name_case_and_trim_blocked(self):
        self.env["crm.stage"].create({"name": "NS Negotiation A3", "team_id": self.team_a.id})
        with self.assertRaises(UserError):
            self.env["crm.stage"].create(
                {"name": "  ns negotiation a3  ", "team_id": self.team_a.id}
            )

    def test_same_name_different_team_allowed(self):
        self.env["crm.stage"].create({"name": "NS Proposal Shared", "team_id": self.team_a.id})
        stage_b = self.env["crm.stage"].create(
            {"name": "NS Proposal Shared", "team_id": self.team_b.id}
        )
        self.assertTrue(stage_b.id)

    def test_same_name_no_team_blocked(self):
        # Both stages without a sales team: treated as the same scope.
        self.env["crm.stage"].create({"name": "NS NoTeam Stage", "team_id": False})
        with self.assertRaises(UserError):
            self.env["crm.stage"].create({"name": "ns noteam stage", "team_id": False})

    def test_rename_to_duplicate_blocked(self):
        self.env["crm.stage"].create({"name": "NS Discovery A6", "team_id": self.team_a.id})
        stage = self.env["crm.stage"].create(
            {"name": "NS Followup A6", "team_id": self.team_a.id}
        )
        with self.assertRaises(UserError):
            stage.write({"name": "  NS DISCOVERY A6  "})

    def test_same_name_no_team_and_team_allowed(self):
        # A team-scoped stage does not conflict with a no-team stage.
        self.env["crm.stage"].create({"name": "NS Mixed Scope", "team_id": False})
        stage_team = self.env["crm.stage"].create(
            {"name": "NS Mixed Scope", "team_id": self.team_a.id}
        )
        self.assertTrue(stage_team.id)
