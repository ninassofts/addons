from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWarehouseNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Warehouse = cls.env["stock.warehouse"]
        cls.company = cls.env.ref("base.main_company")
        cls.company_2 = cls.env["res.company"].create({"name": "NS Test Company 2"})

    def _create_warehouse(self, name, code, company=None, **vals):
        payload = {
            "name": name,
            "code": code,
            "company_id": (company or self.company).id,
        }
        payload.update(vals)
        return self.Warehouse.create(payload)

    def test_unique_name_allowed(self):
        self._create_warehouse("NS Warehouse A1", "NA1")
        self._create_warehouse("NS Warehouse A2", "NA2")

    def test_duplicate_name_blocked_cross_company(self):
        # Core SQL unique(name, company_id) allows different companies, so the
        # Python constraint must block the cross-company duplicate with a
        # friendly UserError.
        self._create_warehouse("NS Warehouse B1", "NB1")
        with self.assertRaises(UserError):
            self._create_warehouse(
                "NS Warehouse B1", "NB2", company=self.company_2
            )

    def test_duplicate_name_case_insensitive_blocked(self):
        self._create_warehouse("NS Warehouse C1", "NC1")
        with self.assertRaises(UserError):
            self._create_warehouse(
                "ns warehouse c1", "NC2", company=self.company_2
            )

    def test_duplicate_name_trimmed_blocked(self):
        self._create_warehouse("NS Warehouse D1", "ND1")
        with self.assertRaises(UserError):
            self._create_warehouse(
                "  NS Warehouse D1  ", "ND2", company=self.company_2
            )

    def test_empty_name_ignored_by_constraint(self):
        empty_wh = self.Warehouse.new(
            {"name": False, "code": "NE1", "company_id": self.company.id}
        )
        empty_wh._check_unique_warehouse_name()
        blank_wh = self.Warehouse.new(
            {"name": "   ", "code": "NE2", "company_id": self.company.id}
        )
        blank_wh._check_unique_warehouse_name()

    def test_write_to_duplicate_name_blocked(self):
        self._create_warehouse("NS Warehouse F1", "NF1")
        warehouse_2 = self._create_warehouse(
            "NS Warehouse F2", "NF2", company=self.company_2
        )
        with self.assertRaises(UserError):
            warehouse_2.write({"name": "NS Warehouse F1"})

    def test_write_same_name_on_same_warehouse_allowed(self):
        warehouse = self._create_warehouse("NS Warehouse G1", "NG1")
        warehouse.write({"name": "NS Warehouse G1"})
        self.assertEqual(warehouse.name, "NS Warehouse G1")

    def test_archived_duplicate_blocked(self):
        archived = self._create_warehouse("NS Warehouse I1", "NI1")
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self._create_warehouse(
                "NS Warehouse I1", "NI2", company=self.company_2
            )
