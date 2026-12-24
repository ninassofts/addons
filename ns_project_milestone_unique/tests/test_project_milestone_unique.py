from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectMilestoneUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Project = cls.env["project.project"]
        cls.Milestone = cls.env["project.milestone"]
        cls.project_a = cls.Project.create({"name": "Project A"})
        cls.project_b = cls.Project.create({"name": "Project B"})

    def test_unique_name_ok(self):
        m = self.Milestone.create({"name": "Kickoff", "project_id": self.project_a.id})
        self.assertTrue(m)

    def test_duplicate_same_project_blocked(self):
        self.Milestone.create({"name": "Phase 1", "project_id": self.project_a.id})
        with self.assertRaises(UserError):
            self.Milestone.create({"name": " phase 1 ", "project_id": self.project_a.id})

    def test_same_name_other_project_allowed(self):
        self.Milestone.create({"name": "Go Live", "project_id": self.project_a.id})
        m2 = self.Milestone.create({"name": "Go Live", "project_id": self.project_b.id})
        self.assertTrue(m2)

    def test_rename_to_duplicate_blocked(self):
        self.Milestone.create({"name": "Design", "project_id": self.project_a.id})
        m = self.Milestone.create({"name": "Build", "project_id": self.project_a.id})
        with self.assertRaises(UserError):
            m.write({"name": "DESIGN"})
