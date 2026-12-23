from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEmployeeBarcodeUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Employee = cls.env["hr.employee"]

    def test_unique_barcode_ok(self):
        emp = self.Employee.create({"name": "Emp A", "barcode": "EMP-UNIQ-001"})
        self.assertTrue(emp.id)

    def test_duplicate_barcode_blocked(self):
        self.Employee.create({"name": "Emp B1", "barcode": "EMP-DUP-001"})
        with self.assertRaises(ValidationError):
            self.Employee.create({"name": "Emp B2", "barcode": "EMP-DUP-001"})

    def test_empty_barcode_allowed(self):
        a = self.Employee.create({"name": "Emp C1", "barcode": False})
        b = self.Employee.create({"name": "Emp C2", "barcode": ""})
        self.assertTrue(a.id)
        self.assertTrue(b.id)

    def test_duplicate_on_write_blocked(self):
        self.Employee.create({"name": "Emp D1", "barcode": "EMP-WRITE-001"})
        e2 = self.Employee.create({"name": "Emp D2", "barcode": "EMP-WRITE-002"})
        with self.assertRaises(ValidationError):
            e2.write({"barcode": "EMP-WRITE-001"})
