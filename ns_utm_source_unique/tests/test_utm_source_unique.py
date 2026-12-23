from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmSourceUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.UtmSource = cls.env["utm.source"]

    def test_create_unique_source_allowed(self):
        source = self.UtmSource.create({"name": "Newsletter 2026 Unique"})
        self.assertTrue(source)

    def test_duplicate_source_blocked(self):
        self.UtmSource.create({"name": "Google Ads Unique Test"})
        with self.assertRaises(ValidationError):
            self.UtmSource.create({"name": "Google Ads Unique Test"})

    def test_duplicate_source_case_insensitive_blocked(self):
        self.UtmSource.create({"name": "Facebook Unique Test"})
        with self.assertRaises(ValidationError):
            self.UtmSource.create({"name": "facebook unique test"})

    def test_duplicate_source_trimmed_blocked(self):
        self.UtmSource.create({"name": "LinkedIn Unique Test"})
        with self.assertRaises(ValidationError):
            self.UtmSource.create({"name": "  LinkedIn Unique Test  "})

    def test_duplicate_against_archived_source_blocked(self):
        archived = self.UtmSource.create({"name": "Twitter Unique Test"})
        archived.active = False
        with self.assertRaises(ValidationError):
            self.UtmSource.create({"name": "twitter unique test"})

    def test_rename_to_duplicate_blocked(self):
        self.UtmSource.create({"name": "Email Unique Test"})
        source = self.UtmSource.create({"name": "SMS Unique Test"})
        with self.assertRaises(ValidationError):
            source.write({"name": "  email unique test  "})
