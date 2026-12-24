from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCrmLostReasonUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.LostReason = cls.env["crm.lost.reason"]

    def test_create_unique_lost_reason(self):
        reason = self.LostReason.create({"name": "Price too high"})
        self.assertTrue(reason.id)

    def test_duplicate_lost_reason_blocked(self):
        self.LostReason.create({"name": "No budget"})
        with self.assertRaises(UserError):
            self.LostReason.create({"name": "No budget"})

    def test_duplicate_case_trim_blocked(self):
        self.LostReason.create({"name": "Bad timing"})
        with self.assertRaises(UserError):
            self.LostReason.create({"name": "  bad TIMING  "})

    def test_duplicate_against_archived_blocked(self):
        reason = self.LostReason.create({"name": "Competitor chosen"})
        reason.action_archive()
        with self.assertRaises(UserError):
            self.LostReason.create({"name": "competitor chosen"})

    def test_rename_to_duplicate_blocked(self):
        self.LostReason.create({"name": "Missing feature"})
        reason = self.LostReason.create({"name": "Other reason"})
        with self.assertRaises(UserError):
            reason.write({"name": " missing FEATURE "})
