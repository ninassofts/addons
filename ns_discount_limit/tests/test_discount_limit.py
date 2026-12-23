from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleDiscountLimit(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({"name": "NS Discount Test Partner"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "NS Discount Test Product",
                "type": "service",
                "list_price": 100.0,
            }
        )
        cls.pricelist = cls.env["product.pricelist"].search(
            [("company_id", "in", [cls.company.id, False])],
            limit=1,
        )
        cls.sale_user_group = cls.env.ref("sales_team.group_sale_salesman")
        cls.sales_manager_group = cls.env.ref("sales_team.group_sale_manager")

        cls.user_sales = cls.env["res.users"].create(
            {
                "name": "NS Sales User",
                "login": "ns_discount_limit_sales_user",
                "email": "ns_sales_user@example.com",
                "groups_id": [Command.set([cls.sale_user_group.id])],
                "company_id": cls.company.id,
                "company_ids": [Command.link(cls.company.id)],
            }
        )
        cls.user_manager = cls.env["res.users"].create(
            {
                "name": "NS Sales Manager",
                "login": "ns_discount_limit_manager_user",
                "email": "ns_manager_user@example.com",
                "groups_id": [Command.set([cls.sales_manager_group.id])],
                "company_id": cls.company.id,
                "company_ids": [Command.link(cls.company.id)],
            }
        )

    def _create_order(self, discount, user=None):
        env = self.env if user is None else self.env(user=user)
        order_vals = {
            "partner_id": self.partner.id,
            "company_id": self.company.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": self.product.id,
                        "product_uom_qty": 1,
                        "price_unit": 100.0,
                        "discount": discount,
                    }
                )
            ],
        }
        if self.pricelist:
            order_vals["pricelist_id"] = self.pricelist.id
        return env["sale.order"].create(order_vals)

    def _set_limit(self, *, enabled, limit, manager_exempt):
        self.company.write(
            {
                "sale_discount_limit_enabled": enabled,
                "sale_discount_limit_percent": limit,
                "sale_discount_limit_manager_exempt": manager_exempt,
            }
        )

    def test_confirm_allowed_when_discount_within_limit(self):
        self._set_limit(enabled=True, limit=10.0, manager_exempt=False)
        order = self._create_order(10.0)
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_confirm_blocked_when_discount_above_limit(self):
        self._set_limit(enabled=True, limit=10.0, manager_exempt=False)
        order = self._create_order(15.0)
        with self.assertRaises(UserError) as err:
            order.action_confirm()
        message = str(err.exception)
        self.assertIn("15.00%", message)
        self.assertIn("10.00%", message)
        self.assertIn(order.order_line.display_name, message)

    def test_manager_exempt_allows_sales_manager(self):
        self._set_limit(enabled=True, limit=10.0, manager_exempt=True)
        order = self._create_order(20.0, user=self.user_manager)
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_manager_exempt_blocks_non_manager(self):
        self._set_limit(enabled=True, limit=10.0, manager_exempt=True)
        order = self._create_order(20.0, user=self.user_sales)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_disabled_limit_does_not_block(self):
        self._set_limit(enabled=False, limit=5.0, manager_exempt=False)
        order = self._create_order(50.0)
        order.action_confirm()
        self.assertEqual(order.state, "sale")

    def test_zero_limit_blocks_any_positive_discount(self):
        self._set_limit(enabled=True, limit=0.0, manager_exempt=False)
        order = self._create_order(1.0)
        with self.assertRaises(UserError):
            order.action_confirm()
