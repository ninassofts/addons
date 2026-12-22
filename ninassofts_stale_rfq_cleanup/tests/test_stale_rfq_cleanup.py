# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): verify res.users group field name (groups_id vs group_ids),
# purchase.order.line uom field name (product_uom vs product_uom_id), and purchase states on Odoo 20.
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleRfqCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.vendor = cls.env["res.partner"].create({
            "name": "Stale RFQ Vendor",
            "supplier_rank": 1,
        })
        cls.buyer = cls.env["res.users"].create({
            "name": "RFQ Buyer",
            "login": "rfq_buyer_test",
            "email": "rfq_buyer@example.com",
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id, cls.env.ref("purchase.group_purchase_user").id])],
        })
        cls.product = cls.env["product.product"].create({
            "name": "Stale RFQ Product",
            "type": "consu",
            "purchase_method": "purchase",
        })

    def _create_rfq(self, name, state="draft", date_order=None, user=None, partner=None):
        order = self.env["purchase.order"].create({
            "partner_id": (partner or self.vendor).id,
            "user_id": (user or self.buyer).id,
            "date_order": date_order or fields.Datetime.now(),
            "order_line": [
                (0, 0, {
                    "name": self.product.display_name,
                    "product_id": self.product.id,
                    "product_qty": 1.0,
                    "product_uom": self.product.uom_po_id.id,
                    "price_unit": 10.0,
                    "date_planned": fields.Datetime.now() + timedelta(days=1),
                })
            ],
        })
        if state == "sent":
            order.write({"state": "sent"})
        elif state == "to approve":
            order.write({"state": "to approve"})
        elif state == "cancel":
            order.button_cancel()
        elif state == "purchase":
            order.button_confirm()
        return order

    def _run_wizard_preview(self, threshold_days=30, date_basis="date_order", buyer=None, partner=None):
        wizard = self.env["ninassofts.stale.rfq.cleanup.wizard"].create({
            "threshold_days": threshold_days,
            "date_basis": date_basis,
            "buyer_id": buyer.id if buyer else False,
            "partner_id": partner.id if partner else False,
        })
        wizard.action_compute_preview()
        return wizard

    def test_preview_only_stale_rfq_states(self):
        old_date = fields.Datetime.now() - timedelta(days=40)
        recent_date = fields.Datetime.now() - timedelta(days=5)

        old_draft = self._create_rfq("OLD-DRAFT", state="draft", date_order=old_date)
        old_sent = self._create_rfq("OLD-SENT", state="sent", date_order=old_date)
        old_to_approve = self._create_rfq("OLD-APPROVE", state="to approve", date_order=old_date)
        recent_draft = self._create_rfq("RECENT-DRAFT", state="draft", date_order=recent_date)
        confirmed_old = self._create_rfq("OLD-CONFIRMED", state="purchase", date_order=old_date)

        wizard = self._run_wizard_preview(threshold_days=30, date_basis="date_order")
        preview_orders = wizard.line_ids.mapped("order_id")

        self.assertIn(old_draft, preview_orders)
        self.assertIn(old_sent, preview_orders)
        self.assertIn(old_to_approve, preview_orders)
        self.assertNotIn(recent_draft, preview_orders)
        self.assertNotIn(confirmed_old, preview_orders)
        self.assertEqual(confirmed_old.state, "purchase")

    def test_cancel_selected_rechecks_and_logs(self):
        old_date = fields.Datetime.now() - timedelta(days=60)
        old_draft = self._create_rfq("TO-CANCEL", state="draft", date_order=old_date)
        old_sent = self._create_rfq("TO-CANCEL-2", state="sent", date_order=old_date)

        wizard = self._run_wizard_preview(threshold_days=30, date_basis="date_order")
        # Deselect one line to verify only selected are cancelled.
        line_to_keep = wizard.line_ids.filtered(lambda l: l.order_id == old_sent)
        line_to_keep.selected = False

        wizard.action_cancel_selected()

        self.assertEqual(old_draft.state, "cancel")
        self.assertEqual(old_sent.state, "sent")

        log = self.env["ninassofts.stale.rfq.cleanup.log"].search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.total_candidates, 1)
        self.assertEqual(log.cancelled_count, 1)
        self.assertEqual(log.skipped_count, 0)
        self.assertEqual(log.error_count, 0)
        self.assertEqual(len(log.line_ids), 1)
        self.assertEqual(log.line_ids.action, "cancelled")

    def test_confirmed_po_is_not_cancelled_by_cleanup(self):
        old_date = fields.Datetime.now() - timedelta(days=90)
        confirmed = self._create_rfq("CONFIRMED", state="purchase", date_order=old_date)
        self.assertEqual(confirmed.state, "purchase")

        # Call service directly with explicit order id to simulate stale/malicious selection.
        result = self.env["ninassofts.stale.rfq.cleanup.log"]._run_cleanup(
            threshold_days=30,
            date_basis="date_order",
            order_ids=[confirmed.id],
            mode="manual",
        )

        self.assertEqual(confirmed.state, "purchase")
        self.assertEqual(result["cancelled"], 0)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["log"].line_ids.action, "skipped")

    def test_recent_rfq_is_skipped_on_server_recheck(self):
        recent_date = fields.Datetime.now() - timedelta(days=2)
        recent = self._create_rfq("RECENT", state="draft", date_order=recent_date)

        result = self.env["ninassofts.stale.rfq.cleanup.log"]._run_cleanup(
            threshold_days=30,
            date_basis="date_order",
            order_ids=[recent.id],
            mode="manual",
        )

        self.assertEqual(recent.state, "draft")
        self.assertEqual(result["cancelled"], 0)
        self.assertEqual(result["skipped"], 1)

    def test_export_csv_requires_preview(self):
        wizard = self.env["ninassofts.stale.rfq.cleanup.wizard"].create({
            "threshold_days": 30,
            "date_basis": "date_order",
        })
        with self.assertRaises(UserError):
            wizard.action_export_csv()

