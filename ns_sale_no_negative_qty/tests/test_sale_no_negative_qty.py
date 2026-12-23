from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleNoNegativeQty(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.sale_block_negative_qty = False
        cls.partner = cls.env["res.partner"].create({"name": "Test Partner Negative Qty"})
        cls.product = cls.env["product.product"].create({
            "name": "Test Product NQ",
            "type": "consu",
            "list_price": 10.0,
        })
        cls.pricelist = cls.env["product.pricelist"].search(
            [("company_id", "in", [cls.company.id, False])],
            limit=1,
        )
        if not cls.pricelist:
            cls.pricelist = cls.env["product.pricelist"].create({
                "name": "Test Pricelist NQ",
                "company_id": cls.company.id,
            })

    def _create_order(self, lines):
        return self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "pricelist_id": self.pricelist.id,
            "order_line": lines,
        })

    def test_confirm_blocked_when_zero_qty_and_enabled(self):
        self.company.sale_block_negative_qty = True
        order = self._create_order([
            Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 0,
            }),
        ])
        with self.assertRaises(UserError) as cm:
            order.action_confirm()
        self.assertIn(self.product.display_name, str(cm.exception))
        self.assertNotEqual(order.state, "sale")

    def test_confirm_blocked_when_negative_qty_and_enabled(self):
        self.company.sale_block_negative_qty = True
        order = self._create_order([
            Command.create({
                "product_id": self.product.id,
                "product_uom_qty": -1,
            }),
        ])
        with self.assertRaises(UserError):
            order.action_confirm()
        self.assertNotEqual(order.state, "sale")

    def test_confirm_allowed_when_positive_qty_and_enabled(self):
        self.company.sale_block_negative_qty = True
        order = self._create_order([
            Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 2,
            }),
        ])
        order.action_confirm()
        self.assertIn(order.state, ("sale", "done"))

    def test_section_and_note_lines_ignored(self):
        self.company.sale_block_negative_qty = True
        order = self._create_order([
            Command.create({
                "display_type": "line_section",
                "name": "Section",
                "product_uom_qty": 0,
            }),
            Command.create({
                "display_type": "line_note",
                "name": "Note",
                "product_uom_qty": 0,
            }),
            Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 1,
            }),
        ])
        order.action_confirm()
        self.assertIn(order.state, ("sale", "done"))

    def test_confirm_allowed_when_disabled_even_with_zero_qty(self):
        self.company.sale_block_negative_qty = False
        order = self._create_order([
            Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 0,
            }),
        ])
        order.action_confirm()
        self.assertIn(order.state, ("sale", "done"))

    def test_error_lists_all_bad_lines(self):
        self.company.sale_block_negative_qty = True
        product2 = self.env["product.product"].create({
            "name": "Second Product NQ",
            "type": "consu",
            "list_price": 5.0,
        })
        order = self._create_order([
            Command.create({"product_id": self.product.id, "product_uom_qty": 0}),
            Command.create({"product_id": product2.id, "product_uom_qty": -2}),
            Command.create({"product_id": self.product.id, "product_uom_qty": 1}),
        ])
        with self.assertRaises(UserError) as cm:
            order.action_confirm()
        message = str(cm.exception)
        self.assertIn(self.product.display_name, message)
        self.assertIn(product2.display_name, message)
        self.assertNotEqual(order.state, "sale")
