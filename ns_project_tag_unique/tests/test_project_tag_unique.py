from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectTagUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["project.tags"].with_context(active_test=False)

    def test_unique_tag_name_ok(self):
        tag = self.Tag.create({"name": "Sprint A Unique 115"})
        self.assertTrue(tag.id)

    def test_duplicate_tag_name_blocked(self):
        self.Tag.create({"name": "Backend Unique 115"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "Backend Unique 115"})

    def test_duplicate_tag_name_case_insensitive_blocked(self):
        self.Tag.create({"name": "Frontend Unique 115"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "frontend unique 115"})

    def test_duplicate_tag_name_trimmed_blocked(self):
        self.Tag.create({"name": "Urgent Unique 115"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "  Urgent Unique 115  "})

    def test_duplicate_on_write_blocked(self):
        self.Tag.create({"name": "Release Unique 115"})
        tag = self.Tag.create({"name": "Release Unique 115 B"})
        with self.assertRaises(ValidationError):
            tag.write({"name": " release unique 115 "})
