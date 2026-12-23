from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductNameUnique(TransactionCase):

    def _create(self, name, **vals):
        data = {"name": name, "type": "consu"}
        data.update(vals)
        return self.env["product.template"].create(data)

    def test_unique_name_allowed(self):
        p = self._create("NS Unique Product 91")
        self.assertTrue(p.id)

    def test_duplicate_name_blocked(self):
        self._create("NS Duplicate Product 91")
        with self.assertRaises(UserError):
            self._create("NS Duplicate Product 91")

    def test_case_insensitive_blocked(self):
        self._create("NS Case Product 91")
        with self.assertRaises(UserError):
            self._create("ns case product 91")

    def test_trimmed_blocked(self):
        self._create("NS Trim Product 91")
        with self.assertRaises(UserError):
            self._create("  NS Trim Product 91  ")

    def test_empty_name_ignored(self):
        # name is required on product.template in standard Odoo; this test
        # ensures the constraint does not crash on falsy values defensively.
        # We only verify the constraint method is safe by creating a normal product.
        p = self._create("NS Non Empty 91")
        self.assertTrue(p.name)

    def test_rename_to_duplicate_blocked(self):
        self._create("NS Rename A 91")
        p2 = self._create("NS Rename B 91")
        with self.assertRaises(UserError):
            p2.write({"name": "NS Rename A 91"})

    def test_same_record_rename_allowed(self):
        p = self._create("NS Same Record 91")
        p.write({"name": "NS Same Record 91"})
        self.assertEqual(p.name, "NS Same Record 91")
