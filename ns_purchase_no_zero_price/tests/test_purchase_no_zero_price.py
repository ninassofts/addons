from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPurchaseNoZeroPrice(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Test Vendor Zero Price"})
        cls.product = cls.env["product.product"].create({
            "name": "Test Product Zero Price",
            "type": "consu",
            "purchase_ok": True,
        })
        cls.uom = cls.env.ref("uom.product_uom_unit")

    def _create_purchase_order(self, price_unit=10.0, name=None):
        return self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "order_line": [
                (0, 0, {
                    "name": name or self.product.display_name,
                    "product_id": self.product.id,
                    "product_qty": 1.0,
                    "product_uom": self.uom.id,
                    "price_unit": price_unit,
                    "date_planned": "2026-01-01 00:00:00",
                }),
            ],
        })

    def test_confirm_blocked_when_zero_price_and_setting_enabled(self):
        self.company.purchase_block_zero_price = True
        order = self._create_purchase_order(price_unit=0.0)
        with self.assertRaises(UserError) as cm:
            order.button_confirm()
        self.assertIn("unit price", str(cm.exception).lower())

    def test_confirm_blocked_when_negative_price_and_setting_enabled(self):
        self.company.purchase_block_zero_price = True
        order = self._create_purchase_order(price_unit=-5.0)
        with self.assertRaises(UserError):
            order.button_confirm()

    def test_confirm_allowed_when_positive_price_and_setting_enabled(self):
        self.company.purchase_block_zero_price = True
        order = self._create_purchase_order(price_unit=10.0)
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done"))

    def test_confirm_allowed_when_zero_price_and_setting_disabled(self):
        self.company.purchase_block_zero_price = False
        order = self._create_purchase_order(price_unit=0.0)
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done"))

    def test_section_and_note_lines_are_ignored(self):
        self.company.purchase_block_zero_price = True
        order = self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "order_line": [
                (0, 0, {
                    "display_type": "line_section",
                    "name": "Section",
                }),
                (0, 0, {
                    "display_type": "line_note",
                    "name": "Note",
                }),
                (0, 0, {
                    "name": self.product.display_name,
                    "product_id": self.product.id,
                    "product_qty": 1.0,
                    "product_uom": self.uom.id,
                    "price_unit": 15.0,
                    "date_planned": "2026-01-01 00:00:00",
                }),
            ],
        })
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done"))

    def test_error_lists_offending_lines(self):
        self.company.purchase_block_zero_price = True
        product_2 = self.env["product.product"].create({
            "name": "Second Product Zero Price",
            "type": "consu",
            "purchase_ok": True,
        })
        order = self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "order_line": [
                (0, 0, {
                    "name": "Line A",
                    "product_id": self.product.id,
                    "product_qty": 1.0,
                    "product_uom": self.uom.id,
                    "price_unit": 0.0,
                    "date_planned": "2026-01-01 00:00:00",
                }),
                (0, 0, {
                    "name": "Line B",
                    "product_id": product_2.id,
                    "product_qty": 2.0,
                    "product_uom": self.uom.id,
                    "price_unit": 0.0,
                    "date_planned": "2026-01-01 00:00:00",
                }),
            ],
        })
        with self.assertRaises(UserError) as cm:
            order.button_confirm()
        message = str(cm.exception)
        self.assertIn("Line A", message)
        self.assertIn("Line B", message)
