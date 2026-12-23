from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMailActivityTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ActivityType = cls.env["mail.activity.type"].with_context(active_test=False)
        cls.type_a = cls.ActivityType.create({"name": "NS Unique Test A"})

    def test_unique_name_allowed(self):
        activity_type = self.ActivityType.create({"name": "NS Unique Test B"})
        self.assertTrue(activity_type)

    def test_duplicate_name_blocked(self):
        with self.assertRaises(UserError):
            self.ActivityType.create({"name": "NS Unique Test A"})

    def test_duplicate_name_case_insensitive_blocked(self):
        with self.assertRaises(UserError):
            self.ActivityType.create({"name": "ns unique test a"})

    def test_duplicate_name_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.ActivityType.create({"name": "  NS Unique Test A  "})

    def test_duplicate_name_case_and_trim_blocked_on_write(self):
        activity_type = self.ActivityType.create({"name": "NS Unique Test C"})
        with self.assertRaises(UserError):
            activity_type.write({"name": "  ns unique test a  "})

    def test_archived_duplicate_blocked(self):
        archived = self.ActivityType.create(
            {"name": "NS Unique Archived", "active": False}
        )
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.ActivityType.create({"name": "ns unique archived"})

    def test_same_record_rename_keeps_name_allowed(self):
        # Re-writing the same logical name on the same record must not self-conflict.
        self.type_a.write({"name": "NS Unique Test A"})
        self.assertEqual(self.type_a.name, "NS Unique Test A")
