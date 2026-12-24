from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRefuseReasonUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reason = cls.env["hr.applicant.refuse.reason"]

    def test_create_unique_refuse_reason(self):
        reason = self.Reason.create({"name": "Salary too low"})
        self.assertTrue(reason.id)

    def test_duplicate_refuse_reason_blocked(self):
        self.Reason.create({"name": "Not a fit"})
        with self.assertRaises(ValidationError):
            self.Reason.create({"name": "Not a fit"})

    def test_duplicate_refuse_reason_case_trim_blocked(self):
        self.Reason.create({"name": "Culture mismatch"})
        with self.assertRaises(ValidationError):
            self.Reason.create({"name": "  culture MISMATCH  "})

    def test_duplicate_refuse_reason_archived_blocked(self):
        reason = self.Reason.create({"name": "Overqualified"})
        reason.active = False
        with self.assertRaises(ValidationError):
            self.Reason.create({"name": "overqualified"})

    def test_rename_to_duplicate_blocked(self):
        self.Reason.create({"name": "Position filled"})
        reason = self.Reason.create({"name": "Position closed"})
        with self.assertRaises(ValidationError):
            reason.write({"name": " position filled "})
