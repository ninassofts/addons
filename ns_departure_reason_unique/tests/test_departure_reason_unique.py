from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDepartureReasonUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reason = cls.env["hr.departure.reason"].with_context(active_test=False)

    def test_unique_name_allowed(self):
        reason = self.Reason.create({"name": "NS Unique Reason Test 1"})
        self.assertTrue(reason.id)

    def test_duplicate_name_blocked(self):
        self.Reason.create({"name": "NS Duplicate Reason"})
        with self.assertRaises(UserError):
            self.Reason.create({"name": "NS Duplicate Reason"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Reason.create({"name": "NS Career Change"})
        with self.assertRaises(UserError):
            self.Reason.create({"name": "ns career change"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Reason.create({"name": "NS Mutual Agreement"})
        with self.assertRaises(UserError):
            self.Reason.create({"name": "  NS Mutual Agreement  "})

    def test_duplicate_on_write_blocked(self):
        self.Reason.create({"name": "NS Original Name"})
        other = self.Reason.create({"name": "NS Other Name"})
        with self.assertRaises(UserError):
            other.write({"name": "ns original name"})
