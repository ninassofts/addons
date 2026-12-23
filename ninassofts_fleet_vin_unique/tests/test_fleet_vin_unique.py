from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetVinUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Vehicle = cls.env["fleet.vehicle"]
        cls.brand = cls.env["fleet.vehicle.model.brand"].create({"name": "TestBrandVIN"})
        cls.model = cls.env["fleet.vehicle.model"].create({"name": "TestModelVIN", "brand_id": cls.brand.id})

    def _vals(self, name, vin):
        return {"name": name, "model_id": self.model.id, "vin_sn": vin}

    def test_unique_vin_ok(self):
        v = self.Vehicle.create(self._vals("V A", "VIN-UNIQ-001"))
        self.assertTrue(v.id)

    def test_duplicate_vin_blocked(self):
        self.Vehicle.create(self._vals("V B1", "VIN-DUP-001"))
        with self.assertRaises(ValidationError):
            self.Vehicle.create(self._vals("V B2", "VIN-DUP-001"))

    def test_duplicate_vin_case_insensitive_blocked(self):
        self.Vehicle.create(self._vals("V C1", "vin-case-001"))
        with self.assertRaises(ValidationError):
            self.Vehicle.create(self._vals("V C2", "VIN-CASE-001"))

    def test_empty_vin_allowed(self):
        a = self.Vehicle.create(self._vals("V D1", False))
        b = self.Vehicle.create(self._vals("V D2", ""))
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_on_write_blocked(self):
        self.Vehicle.create(self._vals("V E1", "VIN-WRITE-001"))
        v2 = self.Vehicle.create(self._vals("V E2", "VIN-WRITE-002"))
        with self.assertRaises(ValidationError):
            v2.write({"vin_sn": "vin-write-001"})
