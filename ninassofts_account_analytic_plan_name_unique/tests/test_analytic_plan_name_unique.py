from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAnalyticPlanNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Plan = cls.env["account.analytic.plan"].with_context(tracking_disable=True)

    def test_unique_name_allowed(self):
        plan = self.Plan.create({"name": "NS Unique Plan A"})
        self.assertTrue(plan.id)

    def test_duplicate_name_blocked_on_create(self):
        self.Plan.create({"name": "NS Duplicate Plan"})
        with self.assertRaises(UserError):
            self.Plan.create({"name": "NS Duplicate Plan"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Plan.create({"name": "NS Case Plan"})
        with self.assertRaises(UserError):
            self.Plan.create({"name": "ns case plan"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Plan.create({"name": "NS Trim Plan"})
        with self.assertRaises(UserError):
            self.Plan.create({"name": "  NS Trim Plan  "})

    def test_duplicate_name_blocked_on_write(self):
        self.Plan.create({"name": "NS Write Original"})
        plan = self.Plan.create({"name": "NS Write Other"})
        with self.assertRaises(UserError):
            plan.write({"name": "ns write original"})

    def test_duplicate_against_archived_plan_blocked(self):
        archived = self.Plan.create({"name": "NS Archived Plan"})
        archived.write({"active": False})
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.Plan.create({"name": "ns archived plan"})
