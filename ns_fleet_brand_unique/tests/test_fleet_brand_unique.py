from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetBrandUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Brand = cls.env["fleet.vehicle.model.brand"]

    def test_unique_name_allowed(self):
        brand = self.Brand.create({"name": "NS Unique Brand"})
        self.assertTrue(brand)

    def test_duplicate_name_blocked(self):
        self.Brand.create({"name": "NS Fleet Brand"})
        with self.assertRaises(UserError):
            self.Brand.create({"name": "NS Fleet Brand"})

    def test_duplicate_name_blocked_case_and_trim(self):
        self.Brand.create({"name": "NS Motors"})
        with self.assertRaises(UserError):
            self.Brand.create({"name": "  ns motors  "})

    def test_rename_to_duplicate_blocked(self):
        self.Brand.create({"name": "NS Alpha"})
        second = self.Brand.create({"name": "NS Beta"})
        with self.assertRaises(UserError):
            second.write({"name": "  NS ALPHA "})

    def test_duplicate_blocked_against_archived(self):
        archived = self.Brand.create({"name": "NS Archived Brand"})
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self.Brand.create({"name": "ns archived brand"})
