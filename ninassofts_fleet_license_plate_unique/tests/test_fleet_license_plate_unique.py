from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetLicensePlateUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Vehicle = cls.env["fleet.vehicle"]
        cls.brand = cls.env["fleet.vehicle.model.brand"].create({"name": "TestBrand"})
        cls.model = cls.env["fleet.vehicle.model"].create({"name": "TestModel", "brand_id": cls.brand.id})

    def _vals(self, name, plate):
        return {"name": name, "model_id": self.model.id, "license_plate": plate}

    def test_unique_plate_ok(self):
        v = self.Vehicle.create(self._vals("V A", "AA-111-AA"))
        self.assertTrue(v.id)

    def test_duplicate_plate_blocked(self):
        self.Vehicle.create(self._vals("V B1", "BB-222-BB"))
        with self.assertRaises(ValidationError):
            self.Vehicle.create(self._vals("V B2", "BB-222-BB"))

    def test_duplicate_case_insensitive_blocked(self):
        self.Vehicle.create(self._vals("V C1", "cc-333-cc"))
        with self.assertRaises(ValidationError):
            self.Vehicle.create(self._vals("V C2", "CC-333-CC"))

    def test_empty_plate_allowed(self):
        a = self.Vehicle.create(self._vals("V D1", False))
        b = self.Vehicle.create(self._vals("V D2", ""))
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_on_write_blocked(self):
        self.Vehicle.create(self._vals("V E1", "EE-555-EE"))
        v2 = self.Vehicle.create(self._vals("V E2", "EE-666-EE"))
        with self.assertRaises(ValidationError):
            v2.write({"license_plate": "ee-555-ee"})
