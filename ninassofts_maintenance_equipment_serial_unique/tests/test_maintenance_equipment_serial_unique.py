from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceEquipmentSerialUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Equipment = cls.env["maintenance.equipment"]

    def test_unique_serial_ok(self):
        eq = self.Equipment.create({"name": "Eq A", "serial_no": "SN-UNIQ-001"})
        self.assertTrue(eq.id)

    def test_duplicate_serial_blocked(self):
        self.Equipment.create({"name": "Eq B1", "serial_no": "SN-DUP-001"})
        with self.assertRaises(ValidationError):
            self.Equipment.create({"name": "Eq B2", "serial_no": "SN-DUP-001"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Equipment.create({"name": "Eq C1", "serial_no": "sn-case-001"})
        with self.assertRaises(ValidationError):
            self.Equipment.create({"name": "Eq C2", "serial_no": "SN-CASE-001"})

    def test_empty_serial_allowed(self):
        a = self.Equipment.create({"name": "Eq D1", "serial_no": False})
        b = self.Equipment.create({"name": "Eq D2", "serial_no": ""})
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_on_write_blocked(self):
        self.Equipment.create({"name": "Eq E1", "serial_no": "SN-WRITE-001"})
        e2 = self.Equipment.create({"name": "Eq E2", "serial_no": "SN-WRITE-002"})
        with self.assertRaises(ValidationError):
            e2.write({"serial_no": "sn-write-001"})
