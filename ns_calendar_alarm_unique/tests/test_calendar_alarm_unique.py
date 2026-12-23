from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCalendarAlarmUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Alarm = cls.env["calendar.alarm"].with_context(active_test=False)

    def _create_alarm(self, name, **vals):
        defaults = {
            "name": name,
            "alarm_type": "notification",
            "duration": 15,
            "interval": "minutes",
        }
        defaults.update(vals)
        return self.Alarm.create(defaults)

    def test_unique_name_allowed(self):
        alarm = self._create_alarm("Reminder A Unique Test")
        self.assertTrue(alarm.id)

    def test_duplicate_name_blocked(self):
        self._create_alarm("Duplicate Alarm Test")
        with self.assertRaises(UserError):
            self._create_alarm("Duplicate Alarm Test")

    def test_duplicate_name_case_insensitive_blocked(self):
        self._create_alarm("Case Alarm Test")
        with self.assertRaises(UserError):
            self._create_alarm("case alarm test")

    def test_duplicate_name_trimmed_blocked(self):
        self._create_alarm("Trim Alarm Test")
        with self.assertRaises(UserError):
            self._create_alarm("  Trim Alarm Test  ")

    def test_rename_to_duplicate_blocked(self):
        self._create_alarm("Original Name Test")
        alarm2 = self._create_alarm("Another Name Test")
        with self.assertRaises(UserError):
            alarm2.write({"name": "Original Name Test"})

    def test_same_name_different_record_not_self_blocked(self):
        # Sanity check: updating a record without changing its name must not fail.
        alarm = self._create_alarm("Stable Name Test")
        alarm.write({"duration": 30})
        self.assertEqual(alarm.duration, 30)
