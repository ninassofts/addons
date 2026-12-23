from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductTagNameUnique(TransactionCase):

    def _create(self, name, **vals):
        data = {"name": name}
        data.update(vals)
        return self.env["product.tag"].create(data)

    def test_unique_name_allowed(self):
        t = self._create("NS Unique Tag 97")
        self.assertTrue(t.id)

    def test_duplicate_name_blocked(self):
        self._create("NS Duplicate Tag 97")
        with self.assertRaises(UserError):
            self._create("NS Duplicate Tag 97")

    def test_case_insensitive_blocked(self):
        self._create("NS Case Tag 97")
        with self.assertRaises(UserError):
            self._create("ns case tag 97")

    def test_trimmed_blocked(self):
        self._create("NS Trim Tag 97")
        with self.assertRaises(UserError):
            self._create("  NS Trim Tag 97  ")

    def test_rename_to_duplicate_blocked(self):
        self._create("NS Rename A 97")
        t2 = self._create("NS Rename B 97")
        with self.assertRaises(UserError):
            t2.write({"name": "NS Rename A 97"})
