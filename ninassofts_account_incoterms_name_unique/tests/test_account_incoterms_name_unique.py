from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountIncotermsNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Incoterm = cls.env["account.incoterms"]

    def test_unique_name_ok(self):
        incoterm = self.Incoterm.create({"name": "UNIQTESTFOO 74A", "code": "U74A"})
        self.assertTrue(incoterm.id)

    def test_duplicate_name_blocked(self):
        self.Incoterm.create({"name": "UNIQTESTDUP 74B", "code": "U74B"})
        with self.assertRaises(UserError):
            self.Incoterm.create({"name": "UNIQTESTDUP 74B", "code": "U74C"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Incoterm.create({"name": "UNIQTESTCASE 74D", "code": "U74D"})
        with self.assertRaises(UserError):
            self.Incoterm.create({"name": "uniqtestcase 74d", "code": "U74E"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Incoterm.create({"name": "UNIQTESTTRIM 74F", "code": "U74F"})
        with self.assertRaises(UserError):
            self.Incoterm.create({"name": "  UNIQTESTTRIM 74F  ", "code": "U74G"})

    def test_same_record_rename_ok(self):
        rec = self.Incoterm.create({"name": "UNIQTESTSELF 74H", "code": "U74H"})
        rec.write({"name": "UNIQTESTSELF 74H RENAMED"})
        self.assertEqual(rec.name, "UNIQTESTSELF 74H RENAMED")

    def test_duplicate_on_write_blocked(self):
        self.Incoterm.create({"name": "UNIQTESTW1 74K", "code": "U74K"})
        rec = self.Incoterm.create({"name": "UNIQTESTW2 74L", "code": "U74L"})
        with self.assertRaises(UserError):
            rec.write({"name": "UNIQTESTW1 74K"})

    def test_duplicate_across_archived_blocked(self):
        rec = self.Incoterm.create({"name": "UNIQTESTARCH 74I", "code": "U74I"})
        rec.action_archive()
        with self.assertRaises(UserError):
            self.Incoterm.create({"name": "UNIQTESTARCH 74I", "code": "U74J"})
