from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectNameUnique(TransactionCase):

    def _create(self, name, **vals):
        data = {"name": name}
        data.update(vals)
        return self.env["project.project"].create(data)

    def test_unique_name_allowed(self):
        p = self._create("NS Unique Project 95")
        self.assertTrue(p.id)

    def test_duplicate_name_blocked(self):
        self._create("NS Duplicate Project 95")
        with self.assertRaises(UserError):
            self._create("NS Duplicate Project 95")

    def test_case_insensitive_blocked(self):
        self._create("NS Case Project 95")
        with self.assertRaises(UserError):
            self._create("ns case project 95")

    def test_trimmed_blocked(self):
        self._create("NS Trim Project 95")
        with self.assertRaises(UserError):
            self._create("  NS Trim Project 95  ")

    def test_rename_to_duplicate_blocked(self):
        self._create("NS Rename A 95")
        p2 = self._create("NS Rename B 95")
        with self.assertRaises(UserError):
            p2.write({"name": "NS Rename A 95"})

    def test_same_record_rename_allowed(self):
        p = self._create("NS Same Record 95")
        p.write({"name": "NS Same Record 95"})
        self.assertEqual(p.name, "NS Same Record 95")
