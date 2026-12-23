from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write(
            {
                "sale_approval_enabled": True,
                "sale_approval_amount_limit": 1000.0,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Test Approval Partner"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Test Approval Service",
                "type": "service",
                "list_price": 100.0,
                "taxes_id": [(6, 0, [])],
            }
        )
        cls.manager_group = cls.env.ref("sales_team.group_sale_manager")
        cls.salesman_group = cls.env.ref("sales_team.group_sale_salesman")
        cls.user_group = cls.env.ref("base.group_user")
        cls.manager = cls.env["res.users"].create(
            {
                "name": "Approval Manager",
                "login": "test_sale_approval_manager",
                "email": "approval_manager@example.com",
                "groups_id": [(6, 0, [cls.user_group.id, cls.manager_group.id])],
            }
        )
        cls.salesman = cls.env["res.users"].create(
            {
                "name": "Approval Salesman",
                "login": "test_sale_approval_salesman",
                "email": "approval_salesman@example.com",
                "groups_id": [(6, 0, [cls.user_group.id, cls.salesman_group.id])],
            }
        )

    def _create_order(self, amount, user=None):
        order_model = self.env["sale.order"]
        if user:
            order_model = order_model.with_user(user)
        return order_model.create(
            {
                "partner_id": self.partner.id,
                "user_id": (user or self.env.user).id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": self.product.name,
                            "product_uom_qty": 1,
                            "price_unit": amount,
                            "tax_id": [(6, 0, [])],
                        },
                    )
                ],
            }
        )

    def test_confirm_below_threshold_is_not_blocked(self):
        order = self._create_order(500.0)
        self.assertFalse(order.sale_approval_required)
        self.assertEqual(order.approval_state, "not_required")
        order.action_confirm()
        self.assertIn(order.state, ("sale", "done"))

    def test_confirm_above_threshold_blocked_without_approval(self):
        order = self._create_order(1500.0)
        self.assertTrue(order.sale_approval_required)
        self.assertEqual(order.approval_state, "not_required")
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_request_approve_and_confirm_as_manager(self):
        order = self._create_order(1500.0, user=self.salesman)
        order.with_user(self.salesman).action_request_sale_approval()
        self.assertEqual(order.approval_state, "to_approve")
        self.assertEqual(order.approval_requested_by, self.salesman)

        order.with_user(self.manager).action_approve_sale_approval()
        self.assertEqual(order.approval_state, "approved")
        self.assertEqual(order.approval_user_id, self.manager)
        self.assertTrue(order.approval_date)

        order.with_user(self.manager).action_confirm()
        self.assertIn(order.state, ("sale", "done"))

    def test_non_manager_cannot_approve(self):
        order = self._create_order(1500.0, user=self.salesman)
        order.with_user(self.salesman).action_request_sale_approval()
        with self.assertRaises(UserError):
            order.with_user(self.salesman).action_approve_sale_approval()

    def test_refusal_blocks_confirmation(self):
        order = self._create_order(1500.0, user=self.salesman)
        order.with_user(self.salesman).action_request_sale_approval()
        order.with_user(self.manager).action_refuse_sale_approval()
        self.assertEqual(order.approval_state, "refused")
        self.assertEqual(order.approval_user_id, self.manager)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_amount_change_resets_approved_order(self):
        order = self._create_order(1500.0, user=self.salesman)
        order.with_user(self.salesman).action_request_sale_approval()
        order.with_user(self.manager).action_approve_sale_approval()
        self.assertEqual(order.approval_state, "approved")

        order.write(
            {
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": self.product.name,
                            "product_uom_qty": 1,
                            "price_unit": 500.0,
                            "tax_id": [(6, 0, [])],
                        },
                    )
                ]
            }
        )
        self.assertTrue(order.sale_approval_required)
        self.assertEqual(order.approval_state, "to_approve")
        self.assertFalse(order.approval_user_id)
        self.assertFalse(order.approval_date)

    def test_disabled_approval_does_not_block(self):
        self.company.write({"sale_approval_enabled": False})
        order = self._create_order(5000.0)
        self.assertFalse(order.sale_approval_required)
        order.action_confirm()
        self.assertIn(order.state, ("sale", "done"))
