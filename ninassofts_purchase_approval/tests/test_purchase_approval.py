from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPurchaseApproval(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({"purchase_approval_enabled": True, "purchase_approval_amount_limit": 100.0})
        cls.partner = cls.env["res.partner"].create({"name": "NS Vendor 96"})
        cls.product = cls.env["product.product"].create({"name": "NS PO Product 96", "type": "consu", "purchase_method": "purchase"})
        cls.manager = cls.env["res.users"].create({
            "name": "NS Purchase Manager 96",
            "login": "ns_purchase_manager_96",
            "email": "ns_purchase_manager_96@example.com",
            "groups_id": [(6, 0, [cls.env.ref("purchase.group_purchase_manager").id, cls.env.ref("base.group_user").id])],
            "company_id": cls.company.id,
            "company_ids": [(6, 0, [cls.company.id])],
        })
        cls.buyer = cls.env["res.users"].create({
            "name": "NS Buyer 96",
            "login": "ns_buyer_96",
            "email": "ns_buyer_96@example.com",
            "groups_id": [(6, 0, [cls.env.ref("purchase.group_purchase_user").id, cls.env.ref("base.group_user").id])],
            "company_id": cls.company.id,
            "company_ids": [(6, 0, [cls.company.id])],
        })

    def _create_po(self, price=150.0):
        return self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {
                "name": self.product.name,
                "product_id": self.product.id,
                "product_qty": 1.0,
                "product_uom": self.product.uom_po_id.id,
                "price_unit": price,
                "date_planned": fields.Datetime.now(),
            })],
        })

    def test_under_limit_confirm_ok(self):
        po = self._create_po(price=50.0)
        po.button_confirm()
        self.assertIn(po.state, ("purchase", "done"))

    def test_over_limit_blocked(self):
        po = self._create_po(price=150.0)
        with self.assertRaises(UserError):
            po.button_confirm()

    def test_request_and_approve_then_confirm(self):
        po = self._create_po(price=150.0)
        po.action_request_purchase_approval()
        self.assertEqual(po.approval_state, "to_approve")
        po.with_user(self.manager).action_approve_purchase_approval()
        self.assertEqual(po.approval_state, "approved")
        po.button_confirm()
        self.assertIn(po.state, ("purchase", "done"))

    def test_non_manager_cannot_approve(self):
        po = self._create_po(price=150.0)
        po.action_request_purchase_approval()
        with self.assertRaises(UserError):
            po.with_user(self.buyer).action_approve_purchase_approval()

    def test_refuse_blocks(self):
        po = self._create_po(price=150.0)
        po.action_request_purchase_approval()
        po.with_user(self.manager).action_refuse_purchase_approval()
        self.assertEqual(po.approval_state, "refused")
        with self.assertRaises(UserError):
            po.button_confirm()
