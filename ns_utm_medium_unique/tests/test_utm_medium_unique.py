from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmMediumUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Medium = cls.env["utm.medium"]

    def test_create_unique_medium_ok(self):
        medium = self.Medium.create({"name": "NinaSofts Unique Medium"})
        self.assertTrue(medium.id)
        self.assertEqual(medium.name, "NinaSofts Unique Medium")

    def test_create_duplicate_medium_blocked(self):
        self.Medium.create({"name": "NinaSofts Duplicate"})
        with self.assertRaises(UserError):
            self.Medium.create({"name": "NinaSofts Duplicate"})

    def test_create_duplicate_case_trim_blocked(self):
        self.Medium.create({"name": "NinaSofts CaseTrim"})
        with self.assertRaises(UserError):
            self.Medium.create({"name": "  ninasofts casetrim  "})

    def test_write_duplicate_case_trim_blocked(self):
        self.Medium.create({"name": "NinaSofts Write A"})
        medium_b = self.Medium.create({"name": "NinaSofts Write B"})
        with self.assertRaises(UserError):
            medium_b.write({"name": "  ninasofts write a  "})

    def test_duplicate_against_archived_medium_blocked(self):
        archived = self.Medium.create({"name": "NinaSofts Archived"})
        archived.action_archive()
        with self.assertRaises(UserError):
            self.Medium.create({"name": "ninasofts archived"})
