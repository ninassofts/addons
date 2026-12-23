from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResourceCalendarNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Calendar = cls.env["resource.calendar"]

    def test_unique_name_ok(self):
        calendar = self.Calendar.create({"name": "Standard 40h"})
        self.assertTrue(calendar.id)

    def test_duplicate_name_blocked(self):
        self.Calendar.create({"name": "Standard Week"})
        with self.assertRaises(ValidationError):
            self.Calendar.create({"name": "Standard Week"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Calendar.create({"name": "Morning Shift"})
        with self.assertRaises(ValidationError):
            self.Calendar.create({"name": "morning shift"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Calendar.create({"name": "Night Shift"})
        with self.assertRaises(ValidationError):
            self.Calendar.create({"name": "  Night Shift  "})

    def test_duplicate_detected_on_write(self):
        self.Calendar.create({"name": "Office Hours"})
        other = self.Calendar.create({"name": "Other Hours"})
        with self.assertRaises(ValidationError):
            other.write({"name": "office hours"})

    def test_duplicate_detected_against_archived(self):
        archived = self.Calendar.create({"name": "Archived Schedule"})
        archived.write({"active": False})
        with self.assertRaises(ValidationError):
            self.Calendar.create({"name": "Archived Schedule"})
