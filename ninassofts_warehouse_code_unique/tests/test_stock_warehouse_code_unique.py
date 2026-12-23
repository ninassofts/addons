from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWarehouseCodeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Warehouse = cls.env["stock.warehouse"]
        cls.company = cls.env.ref("base.main_company")
        cls.company_2 = cls.env["res.company"].create({"name": "NS Test Company 2"})

    def _create_warehouse(self, name, code, **vals):
        payload = {
            "name": name,
            "code": code,
            "company_id": self.company.id,
        }
        payload.update(vals)
        return self.Warehouse.create(payload)

    def test_unique_code_allowed(self):
        warehouse_1 = self._create_warehouse("NS Warehouse A1", "NA1")
        warehouse_2 = self._create_warehouse("NS Warehouse A2", "NA2")
        self.assertEqual(warehouse_1.code, "NA1")
        self.assertEqual(warehouse_2.code, "NA2")

    def test_duplicate_code_blocked(self):
        self._create_warehouse("NS Warehouse B1", "NB1")
        with self.assertRaises(UserError):
            self._create_warehouse("NS Warehouse B2", "NB1")

    def test_duplicate_code_case_insensitive_blocked(self):
        self._create_warehouse("NS Warehouse C1", "NC1")
        with self.assertRaises(UserError):
            self._create_warehouse("NS Warehouse C2", "nc1")

    def test_duplicate_code_trimmed_blocked(self):
        self._create_warehouse("NS Warehouse D1", "ND1")
        with self.assertRaises(UserError):
            self._create_warehouse("NS Warehouse D2", "  ND1  ")

    def test_empty_code_ignored_by_constraint(self):
        # The constraint must ignore empty/whitespace values. We exercise the guard
        # directly to avoid coupling with base required-field behavior on warehouse.code.
        empty_wh = self.Warehouse.new({"name": "Empty Code WH", "code": False})
        empty_wh._check_unique_warehouse_code()
        blank_wh = self.Warehouse.new({"name": "Blank Code WH", "code": "   "})
        blank_wh._check_unique_warehouse_code()

    def test_write_to_duplicate_code_blocked(self):
        self._create_warehouse("NS Warehouse F1", "NF1")
        warehouse_2 = self._create_warehouse("NS Warehouse F2", "NF2")
        with self.assertRaises(UserError):
            warehouse_2.write({"code": "NF1"})

    def test_write_same_code_on_same_warehouse_allowed(self):
        warehouse = self._create_warehouse("NS Warehouse G1", "NG1")
        warehouse.write({"code": "NG1"})
        self.assertEqual(warehouse.code, "NG1")

    def test_cross_company_duplicate_blocked(self):
        self._create_warehouse("NS Warehouse H1", "NH1", company_id=self.company.id)
        with self.assertRaises(UserError):
            self._create_warehouse(
                "NS Warehouse H2",
                "NH1",
                company_id=self.company_2.id,
            )
