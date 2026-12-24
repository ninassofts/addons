from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDeliveryCarrierUniqueName(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})
        cls.product_a = cls.env["product.product"].create({
            "name": "Delivery Product A",
            "type": "service",
            "sale_ok": False,
            "purchase_ok": False,
            "company_id": cls.company_a.id,
        })
        cls.product_a2 = cls.env["product.product"].create({
            "name": "Delivery Product A2",
            "type": "service",
            "sale_ok": False,
            "purchase_ok": False,
            "company_id": cls.company_a.id,
        })
        cls.product_b = cls.env["product.product"].create({
            "name": "Delivery Product B",
            "type": "service",
            "sale_ok": False,
            "purchase_ok": False,
            "company_id": cls.company_b.id,
        })
        cls.product_no_company = cls.env["product.product"].create({
            "name": "Delivery Product Shared",
            "type": "service",
            "sale_ok": False,
            "purchase_ok": False,
            "company_id": False,
        })
        cls.product_no_company_2 = cls.env["product.product"].create({
            "name": "Delivery Product Shared 2",
            "type": "service",
            "sale_ok": False,
            "purchase_ok": False,
            "company_id": False,
        })

    def _create_carrier(self, name, product, company=None, **extra):
        vals = {
            "name": name,
            "delivery_type": "fixed",
            "fixed_price": 0.0,
            "product_id": product.id,
        }
        # company_id is related to product_id.company_id in standard delivery;
        # set it explicitly only when requested to exercise the constraint scope.
        if company is not None:
            vals["company_id"] = company.id
        vals.update(extra)
        return self.env["delivery.carrier"].create(vals)

    def test_unique_name_ok(self):
        carrier = self._create_carrier("Express A", product=self.product_a, company=self.company_a)
        self.assertTrue(carrier.id)

    def test_duplicate_name_blocked_same_company(self):
        self._create_carrier("Express B", product=self.product_a, company=self.company_a)
        with self.assertRaises(UserError):
            self._create_carrier("Express B", product=self.product_a2, company=self.company_a)

    def test_duplicate_name_blocked_case_insensitive_trimmed(self):
        self._create_carrier("  Fast Ship  ", product=self.product_a, company=self.company_a)
        with self.assertRaises(UserError):
            self._create_carrier("fast ship", product=self.product_a2, company=self.company_a)

    def test_same_name_allowed_different_companies(self):
        carrier_a = self._create_carrier("Same Name", product=self.product_a, company=self.company_a)
        carrier_b = self._create_carrier("Same Name", product=self.product_b, company=self.company_b)
        self.assertNotEqual(carrier_a.company_id, carrier_b.company_id)
        self.assertEqual((carrier_a.name or "").strip().casefold(), (carrier_b.name or "").strip().casefold())

    def test_duplicate_blocked_when_both_without_company(self):
        self._create_carrier("Global Carrier", product=self.product_no_company, company=False)
        with self.assertRaises(UserError):
            self._create_carrier("GLOBAL CARRIER", product=self.product_no_company_2, company=False)

    def test_duplicate_blocked_against_archived_carrier(self):
        carrier = self._create_carrier("Archived Name", product=self.product_a, company=self.company_a)
        carrier.action_archive()
        with self.assertRaises(UserError):
            self._create_carrier("archived name", product=self.product_a2, company=self.company_a)
