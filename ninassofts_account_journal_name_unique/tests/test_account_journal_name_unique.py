from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountJournalNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Journal = cls.env["account.journal"]

    def test_create_unique_name_allowed(self):
        journal = self.Journal.create(
            {
                "name": "Bank",
                "code": "BNK01",
                "type": "bank",
            }
        )
        self.assertEqual(journal.name, "Bank")

    def test_create_duplicate_name_blocked(self):
        self.Journal.create(
            {
                "name": "Cash",
                "code": "CSH01",
                "type": "cash",
            }
        )
        with self.assertRaises(UserError):
            self.Journal.create(
                {
                    "name": "Cash",
                    "code": "CSH02",
                    "type": "cash",
                }
            )

    def test_case_insensitive_duplicate_blocked(self):
        self.Journal.create(
            {
                "name": "Sales",
                "code": "SAL01",
                "type": "sale",
            }
        )
        with self.assertRaises(UserError):
            self.Journal.create(
                {
                    "name": "sales",
                    "code": "SAL02",
                    "type": "sale",
                }
            )

    def test_trimmed_duplicate_blocked(self):
        self.Journal.create(
            {
                "name": "Purchase",
                "code": "PUR01",
                "type": "purchase",
            }
        )
        with self.assertRaises(UserError):
            self.Journal.create(
                {
                    "name": "  Purchase  ",
                    "code": "PUR02",
                    "type": "purchase",
                }
            )

    def test_empty_name_allowed(self):
        j1 = self.Journal.create(
            {
                "name": "",
                "code": "EMP01",
                "type": "sale",
            }
        )
        j2 = self.Journal.create(
            {
                "name": "   ",
                "code": "EMP02",
                "type": "sale",
            }
        )
        self.assertFalse(j1.name)
        self.assertFalse(j2.name)

    def test_write_duplicate_name_blocked(self):
        self.Journal.create(
            {
                "name": "Write Base",
                "code": "WRB01",
                "type": "sale",
            }
        )
        journal = self.Journal.create(
            {
                "name": "Write Target",
                "code": "WRB02",
                "type": "sale",
            }
        )
        with self.assertRaises(UserError):
            journal.write({"name": "Write Base"})

    def test_archived_duplicate_blocked(self):
        journal = self.Journal.create(
            {
                "name": "Archived Journal",
                "code": "ARC01",
                "type": "sale",
            }
        )
        journal.write({"active": False})
        with self.assertRaises(UserError):
            self.Journal.create(
                {
                    "name": "Archived Journal",
                    "code": "ARC02",
                    "type": "sale",
                }
            )
