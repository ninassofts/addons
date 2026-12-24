from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestIncotermUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Incoterm = cls.env["account.incoterms"].with_context(active_test=False)

    def test_create_unique_incoterm_ok(self):
        incoterm = self.Incoterm.create(
            {
                "name": "Test Unique Incoterm XYZ",
                "code": "Z99",
            }
        )
        self.assertTrue(incoterm.id)

    def test_create_duplicate_name_blocked(self):
        self.Incoterm.create(
            {
                "name": "My Test Incoterm",
                "code": "Z01",
            }
        )
        with self.assertRaises(UserError):
            self.Incoterm.create(
                {
                    "name": "My Test Incoterm",
                    "code": "Z02",
                }
            )

    def test_create_duplicate_name_case_insensitive_blocked(self):
        self.Incoterm.create(
            {
                "name": "Case Test Incoterm",
                "code": "Z03",
            }
        )
        with self.assertRaises(UserError):
            self.Incoterm.create(
                {
                    "name": "case test incoterm",
                    "code": "Z04",
                }
            )

    def test_create_duplicate_name_trimmed_blocked(self):
        self.Incoterm.create(
            {
                "name": "Trim Test Incoterm",
                "code": "Z05",
            }
        )
        with self.assertRaises(UserError):
            self.Incoterm.create(
                {
                    "name": "  Trim Test Incoterm  ",
                    "code": "Z06",
                }
            )

    def test_write_duplicate_name_blocked(self):
        self.Incoterm.create(
            {
                "name": "Write Original",
                "code": "Z07",
            }
        )
        incoterm = self.Incoterm.create(
            {
                "name": "Write Other",
                "code": "Z08",
            }
        )
        with self.assertRaises(UserError):
            incoterm.write({"name": "Write Original"})

    def test_duplicate_against_archived_blocked(self):
        archived = self.Incoterm.create(
            {
                "name": "Archived Incoterm",
                "code": "Z09",
                "active": False,
            }
        )
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.Incoterm.create(
                {
                    "name": "archived incoterm",
                    "code": "Z10",
                }
            )
