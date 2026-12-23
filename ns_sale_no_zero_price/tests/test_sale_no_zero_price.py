from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleNoZeroPrice(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "NS Zero Price Partner"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "NS Zero Price Product",
                "type": "service",
                "list_price": 100.0,
            }
        )
        cls.product_2 = cls.env["product.product"].create(
            {
                "name": "NS Zero Price Product 2",
                "type": "service",
                "list_price": 50.0,
            }
        )
        cls.pricelist = cls.env["product.pricelist"].search(
            [("company_id", "in", [cls.company.id, False])],
            limit=1,
        )

    def _create_order(self, lines, company=None):
        company = company or self.company
        order_vals = {
            "partner_id": self.partner.id,
            "company_id": company.id,
            "order_line": lines,
        }
        if self.pricelist:
            order_vals["pricelist_id"] = self.pricelist.id
        return self.env["sale.order"].create(order_vals)

    def _product_line(self, product, price_unit, qty=1.0):
        return Command.create(
            {
                "product_id": product.id,
                "product_uom_qty": qty,
                "price_unit": price_unit,
            }
        )

    def _set_block(self, enabled):
        self.company.write({"sale_block_zero_price": enabled})

    def test_confirm_allowed_when_price_positive(self):
        self._set_block(True)
        order = self._create_order([self._product_line(self.product, 10.0)])
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_confirm_blocked_when_price_zero(self):
        self._set_block(True)
        order = self._create_order([self._product_line(self.product, 0.0)])
        with self.assertRaises(UserError) as err:
            order.action_confirm()
        message = str(err.exception)
        self.assertIn(order.name, message)
        self.assertIn("NS Zero Price Product", message)
        self.assertIn("0.00", message)

    def test_confirm_blocked_when_price_negative(self):
        self._set_block(True)
        order = self._create_order([self._product_line(self.product, -5.0)])
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_confirm_blocked_lists_all_offending_lines(self):
        self._set_block(True)
        order = self._create_order(
            [
                self._product_line(self.product, 0.0),
                self._product_line(self.product_2, -1.0),
                self._product_line(self.product, 25.0),
            ]
        )
        with self.assertRaises(UserError) as err:
            order.action_confirm()
        message = str(err.exception)
        self.assertIn("NS Zero Price Product", message)
        self.assertIn("NS Zero Price Product 2", message)

    def test_section_and_note_lines_are_ignored(self):
        self._set_block(True)
        order = self._create_order(
            [
                Command.create(
                    {
                        "display_type": "line_section",
                        "name": "Section",
                    }
                ),
                Command.create(
                    {
                        "display_type": "line_note",
                        "name": "Note",
                    }
                ),
                self._product_line(self.product, 15.0),
            ]
        )
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_disabled_allows_zero_price(self):
        self._set_block(False)
        order = self._create_order([self._product_line(self.product, 0.0)])
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_disabled_by_default(self):
        # Default should be False: standard behavior preserved without configuration.
        company = self.env["res.company"].create({"name": "NS Zero Price Company"})
        self.assertFalse(company.sale_block_zero_price)
