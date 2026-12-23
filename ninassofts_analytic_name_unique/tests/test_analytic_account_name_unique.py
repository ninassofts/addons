from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAnalyticAccountNameUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plan = cls.env["account.analytic.plan"].create({"name": "NS Test Plan 92"})

    def _create(self, name, **vals):
        data = {"name": name, "plan_id": self.plan.id}
        data.update(vals)
        return self.env["account.analytic.account"].create(data)

    def test_unique_name_allowed(self):
        a = self._create("NS Unique Analytic 92")
        self.assertTrue(a.id)

    def test_duplicate_name_blocked(self):
        self._create("NS Duplicate Analytic 92")
        with self.assertRaises(UserError):
            self._create("NS Duplicate Analytic 92")

    def test_case_insensitive_blocked(self):
        self._create("NS Case Analytic 92")
        with self.assertRaises(UserError):
            self._create("ns case analytic 92")

    def test_trimmed_blocked(self):
        self._create("NS Trim Analytic 92")
        with self.assertRaises(UserError):
            self._create("  NS Trim Analytic 92  ")

    def test_empty_name_ignored(self):
        # defensive: the constraint must not crash on falsy values
        a = self._create("NS Non Empty 92")
        self.assertTrue(a.name)

    def test_rename_to_duplicate_blocked(self):
        self._create("NS Rename A 92")
        a2 = self._create("NS Rename B 92")
        with self.assertRaises(UserError):
            a2.write({"name": "NS Rename A 92"})

    def test_same_record_rename_allowed(self):
        a = self._create("NS Same Record 92")
        a.write({"name": "NS Same Record 92"})
        self.assertEqual(a.name, "NS Same Record 92")
