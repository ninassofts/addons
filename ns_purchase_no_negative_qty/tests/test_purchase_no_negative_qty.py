from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPurchaseNoNegativeQty(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "Test Vendor - Negative Qty"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test Purchase Product",
                "type": "consu",
                "purchase_ok": True,
            }
        )
        cls.uom = cls.product.uom_po_id

    def _create_purchase_order(self, qty=1.0):
        return self.env["purchase.order"].create(
            {
                "partner_id": self.partner.id,
                "company_id": self.company.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": self.product.name,
                            "product_qty": qty,
                            "product_uom": self.uom.id,
                            "price_unit": 10.0,
                            "date_planned": "2026-01-01 00:00:00",
                        },
                    )
                ],
            }
        )

    def test_confirm_positive_qty_allowed_when_enabled(self):
        self.company.purchase_block_negative_qty = True
        order = self._create_purchase_order(qty=5.0)
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done", "to approve"))

    def test_confirm_zero_qty_blocked_when_enabled(self):
        self.company.purchase_block_negative_qty = True
        order = self._create_purchase_order(qty=0.0)
        with self.assertRaises(UserError) as err:
            order.button_confirm()
        self.assertIn(order.display_name, str(err.exception))
        self.assertIn("quantity less than or equal to zero", str(err.exception))

    def test_confirm_negative_qty_blocked_when_enabled(self):
        self.company.purchase_block_negative_qty = True
        order = self._create_purchase_order(qty=-2.0)
        with self.assertRaises(UserError) as err:
            order.button_confirm()
        self.assertIn(self.product.name, str(err.exception))

    def test_section_and_note_lines_are_ignored(self):
        self.company.purchase_block_negative_qty = True
        order = self.env["purchase.order"].create(
            {
                "partner_id": self.partner.id,
                "company_id": self.company.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "display_type": "line_section",
                            "name": "Section",
                            "product_qty": 0.0,
                            "price_unit": 0.0,
                            "product_uom": False,
                            "product_id": False,
                            "date_planned": False,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": self.product.name,
                            "product_qty": 3.0,
                            "product_uom": self.uom.id,
                            "price_unit": 10.0,
                            "date_planned": "2026-01-01 00:00:00",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "display_type": "line_note",
                            "name": "Note",
                            "product_qty": 0.0,
                            "price_unit": 0.0,
                            "product_uom": False,
                            "product_id": False,
                            "date_planned": False,
                        },
                    ),
                ],
            }
        )
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done", "to approve"))

    def test_negative_qty_allowed_when_disabled(self):
        self.company.purchase_block_negative_qty = False
        order = self._create_purchase_order(qty=-1.0)
        order.button_confirm()
        self.assertIn(order.state, ("purchase", "done", "to approve"))
