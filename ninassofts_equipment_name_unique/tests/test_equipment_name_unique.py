from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEquipmentNameUnique(TransactionCase):

    def _create(self, name, **vals):
        data = {"name": name}
        data.update(vals)
        return self.env["maintenance.equipment"].create(data)

    def test_unique_name_allowed(self):
        e = self._create("NS Unique Equipment 93")
        self.assertTrue(e.id)

    def test_duplicate_name_blocked(self):
        self._create("NS Duplicate Equipment 93")
        with self.assertRaises(UserError):
            self._create("NS Duplicate Equipment 93")

    def test_case_insensitive_blocked(self):
        self._create("NS Case Equipment 93")
        with self.assertRaises(UserError):
            self._create("ns case equipment 93")

    def test_trimmed_blocked(self):
        self._create("NS Trim Equipment 93")
        with self.assertRaises(UserError):
            self._create("  NS Trim Equipment 93  ")

    def test_rename_to_duplicate_blocked(self):
        self._create("NS Rename A 93")
        e2 = self._create("NS Rename B 93")
        with self.assertRaises(UserError):
            e2.write({"name": "NS Rename A 93"})

    def test_same_record_rename_allowed(self):
        e = self._create("NS Same Record 93")
        e.write({"name": "NS Same Record 93"})
        self.assertEqual(e.name, "NS Same Record 93")
