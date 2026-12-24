from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResourceCalendarUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "NS Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "NS Company B"})
        cls.Calendar = cls.env["resource.calendar"]

    def test_create_unique_name_allowed(self):
        calendar = self.Calendar.create(
            {
                "name": "Standard 40h A",
                "company_id": self.company_a.id,
            }
        )
        self.assertTrue(calendar.id)

    def test_duplicate_name_same_company_blocked(self):
        self.Calendar.create(
            {
                "name": "Standard 40h",
                "company_id": self.company_a.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.Calendar.create(
                {
                    "name": "Standard 40h",
                    "company_id": self.company_a.id,
                }
            )

    def test_duplicate_name_case_insensitive_and_trimmed_blocked(self):
        self.Calendar.create(
            {
                "name": "Morning Shift",
                "company_id": self.company_a.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.Calendar.create(
                {
                    "name": "  morning shift  ",
                    "company_id": self.company_a.id,
                }
            )

    def test_duplicate_name_case_insensitive_blocked_on_write(self):
        self.Calendar.create(
            {
                "name": "Evening Shift",
                "company_id": self.company_a.id,
            }
        )
        other = self.Calendar.create(
            {
                "name": "Night Shift",
                "company_id": self.company_a.id,
            }
        )
        with self.assertRaises(ValidationError):
            other.write({"name": "evening shift"})

    def test_same_name_different_companies_allowed(self):
        self.Calendar.create(
            {
                "name": "Shared Name",
                "company_id": self.company_a.id,
            }
        )
        other = self.Calendar.create(
            {
                "name": "Shared Name",
                "company_id": self.company_b.id,
            }
        )
        self.assertTrue(other.id)

    def test_same_name_both_without_company_blocked(self):
        self.Calendar.create(
            {
                "name": "Global Schedule",
                "company_id": False,
            }
        )
        with self.assertRaises(ValidationError):
            self.Calendar.create(
                {
                    "name": " global schedule ",
                    "company_id": False,
                }
            )

    def test_same_name_company_and_no_company_allowed(self):
        self.Calendar.create(
            {
                "name": "Mixed Scope",
                "company_id": False,
            }
        )
        other = self.Calendar.create(
            {
                "name": "Mixed Scope",
                "company_id": self.company_a.id,
            }
        )
        self.assertTrue(other.id)

    def test_archived_duplicate_blocked(self):
        archived = self.Calendar.create(
            {
                "name": "Archived Schedule",
                "company_id": self.company_a.id,
            }
        )
        archived.action_archive()
        with self.assertRaises(ValidationError):
            self.Calendar.create(
                {
                    "name": "Archived Schedule",
                    "company_id": self.company_a.id,
                }
            )
