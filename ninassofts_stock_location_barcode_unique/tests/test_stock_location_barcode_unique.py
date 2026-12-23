from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockLocationBarcodeUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Location = cls.env["stock.location"]
        cls.parent = cls.Location.search([("usage", "=", "internal")], limit=1)
        if not cls.parent:
            cls.parent = cls.Location.create({"name": "Test Parent", "usage": "internal"})

    def test_unique_barcode_ok(self):
        loc = self.Location.create({
            "name": "Loc A",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "LOC-UNIQ-001",
        })
        self.assertTrue(loc.id)

    def test_duplicate_barcode_blocked(self):
        self.Location.create({
            "name": "Loc B1",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "LOC-DUP-001",
        })
        with self.assertRaises(ValidationError):
            self.Location.create({
                "name": "Loc B2",
                "usage": "internal",
                "location_id": self.parent.id,
                "barcode": "LOC-DUP-001",
            })

    def test_empty_barcode_allowed(self):
        a = self.Location.create({
            "name": "Loc C1",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": False,
        })
        b = self.Location.create({
            "name": "Loc C2",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "",
        })
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_trimmed_blocked(self):
        self.Location.create({
            "name": "Loc D1",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "LOC-TRIM-001",
        })
        with self.assertRaises(ValidationError):
            self.Location.create({
                "name": "Loc D2",
                "usage": "internal",
                "location_id": self.parent.id,
                "barcode": "  LOC-TRIM-001  ",
            })

    def test_duplicate_on_write_blocked(self):
        self.Location.create({
            "name": "Loc E1",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "LOC-WRITE-001",
        })
        loc2 = self.Location.create({
            "name": "Loc E2",
            "usage": "internal",
            "location_id": self.parent.id,
            "barcode": "LOC-WRITE-002",
        })
        with self.assertRaises(ValidationError):
            loc2.write({"barcode": "LOC-WRITE-001"})
