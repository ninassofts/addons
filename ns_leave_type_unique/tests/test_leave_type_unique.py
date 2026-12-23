from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLeaveTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "NS Test Company B"})

    def _create_leave_type(self, name, company=None, **extra):
        vals = {"name": name}
        if company is not None:
            # Empty recordset means "no company" (global).
            vals["company_id"] = company.id
        vals.update(extra)
        return self.env["hr.leave.type"].create(vals)

    def test_unique_name_allowed(self):
        leave_type = self._create_leave_type("NS Unique A", company=self.company_a)
        self.assertTrue(leave_type.id)

    def test_duplicate_name_blocked_same_company(self):
        self._create_leave_type("NS Vacation", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_leave_type("NS Vacation", company=self.company_a)

    def test_duplicate_name_case_insensitive_blocked(self):
        self._create_leave_type("NS Sick Leave", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_leave_type("ns sick leave", company=self.company_a)

    def test_duplicate_name_trimmed_blocked(self):
        self._create_leave_type("NS PTO", company=self.company_a)
        with self.assertRaises(UserError):
            self._create_leave_type("  NS PTO  ", company=self.company_a)

    def test_duplicate_name_blocked_when_archived(self):
        leave_type = self._create_leave_type("NS Archived", company=self.company_a)
        leave_type.action_archive()
        with self.assertRaises(UserError):
            self._create_leave_type("ns archived", company=self.company_a)

    def test_same_name_allowed_different_companies(self):
        leave_type_a = self._create_leave_type("NS Shared Name", company=self.company_a)
        leave_type_b = self._create_leave_type("NS Shared Name", company=self.company_b)
        self.assertNotEqual(leave_type_a.id, leave_type_b.id)

    def test_duplicate_blocked_when_both_without_company(self):
        no_company = self.env["res.company"]
        self._create_leave_type("NS Global Leave", company=no_company)
        with self.assertRaises(UserError):
            self._create_leave_type("NS Global Leave", company=no_company)

    def test_same_name_allowed_one_with_company_other_without(self):
        # Per spec: blocked only for same company OR both without company.
        no_company = self.env["res.company"]
        self._create_leave_type("NS Mixed Scope", company=self.company_a)
        leave_type_global = self._create_leave_type("NS Mixed Scope", company=no_company)
        self.assertTrue(leave_type_global.id)

    def test_rename_to_duplicate_blocked(self):
        self._create_leave_type("NS Original", company=self.company_a)
        leave_type = self._create_leave_type("NS Other", company=self.company_a)
        with self.assertRaises(UserError):
            leave_type.write({"name": "ns original"})
