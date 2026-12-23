from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAnalyticAccountCodeUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.AA = cls.env["account.analytic.account"]
        # plan may be required in some versions; handle defensively
        cls.plan = False
        if "plan_id" in cls.AA._fields:
            plan_model = cls.env.get("account.analytic.plan")
            if plan_model is not None:
                cls.plan = plan_model.search([], limit=1)
                if not cls.plan:
                    try:
                        cls.plan = plan_model.create({"name": "Test Plan"})
                    except Exception:
                        cls.plan = False

    def _vals(self, name, code):
        vals = {"name": name, "code": code}
        if self.plan and "plan_id" in self.AA._fields:
            vals["plan_id"] = self.plan.id
        return vals

    def test_unique_code_ok(self):
        if "code" not in self.AA._fields:
            self.skipTest("code field not present on account.analytic.account")
        a = self.AA.create(self._vals("AA A", "AA-001"))
        self.assertTrue(a.id)

    def test_duplicate_code_blocked(self):
        if "code" not in self.AA._fields:
            self.skipTest("code field not present on account.analytic.account")
        self.AA.create(self._vals("AA B1", "AA-DUP-001"))
        with self.assertRaises(ValidationError):
            self.AA.create(self._vals("AA B2", "AA-DUP-001"))

    def test_empty_code_allowed(self):
        if "code" not in self.AA._fields:
            self.skipTest("code field not present on account.analytic.account")
        a = self.AA.create(self._vals("AA C1", False))
        b = self.AA.create(self._vals("AA C2", ""))
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_on_write_blocked(self):
        if "code" not in self.AA._fields:
            self.skipTest("code field not present on account.analytic.account")
        self.AA.create(self._vals("AA D1", "AA-WRITE-001"))
        a2 = self.AA.create(self._vals("AA D2", "AA-WRITE-002"))
        with self.assertRaises(ValidationError):
            a2.write({"code": "aa-write-001"})
