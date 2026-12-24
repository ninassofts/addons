from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMailActivityPlanUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})
        cls.Plan = cls.env["mail.activity.plan"]

    def _create_plan(self, name, company=None, **extra):
        vals = {
            "name": name,
            "res_model": "res.partner",
            "company_id": self.company.id if company is None else company.id,
        }
        vals.update(extra)
        return self.Plan.create(vals)

    def test_unique_name_same_company_allowed_when_different(self):
        plan1 = self._create_plan("Onboarding")
        plan2 = self._create_plan("Offboarding")
        self.assertTrue(plan1)
        self.assertTrue(plan2)

    def test_duplicate_name_same_company_blocked(self):
        self._create_plan("Onboarding")
        with self.assertRaises(UserError):
            self._create_plan("Onboarding")

    def test_duplicate_name_case_insensitive_trim_blocked(self):
        self._create_plan("  Onboarding  ")
        with self.assertRaises(UserError):
            self._create_plan("onboarding")
        with self.assertRaises(UserError):
            self._create_plan("  ONBOARDING  ")

    def test_duplicate_name_different_company_allowed(self):
        self._create_plan("Onboarding", company=self.company)
        plan_b = self._create_plan("Onboarding", company=self.company_b)
        self.assertTrue(plan_b)

    def test_duplicate_name_archived_blocked(self):
        plan = self._create_plan("Archived Plan")
        plan.action_archive()
        self.assertFalse(plan.active)
        with self.assertRaises(UserError):
            self._create_plan("archived plan")

    def test_rename_to_duplicate_blocked(self):
        self._create_plan("Sales")
        plan2 = self._create_plan("Support")
        with self.assertRaises(UserError):
            plan2.write({"name": " sales "})

    def test_false_company_scope_separate_from_company(self):
        # Same name allowed when scope differs (company-specific vs global False).
        self._create_plan("Global Plan", company=self.company)
        plan_global = self.Plan.create({
            "name": "Global Plan",
            "res_model": "res.partner",
            "company_id": False,
        })
        self.assertTrue(plan_global)

    def test_false_company_duplicate_blocked(self):
        self.Plan.create({
            "name": "Global Plan",
            "res_model": "res.partner",
            "company_id": False,
        })
        with self.assertRaises(UserError):
            self.Plan.create({
                "name": " global plan ",
                "res_model": "res.partner",
                "company_id": False,
            })