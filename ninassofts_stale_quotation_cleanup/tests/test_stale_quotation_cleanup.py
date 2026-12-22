from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleQuotationCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Stale Cleanup Partner"})
        cls.partner_other = cls.env["res.partner"].create({"name": "Other Partner"})
        cls.team = cls.env["crm.team"].create({"name": "Cleanup Team"})
        cls.salesperson = cls.env["res.users"].create(
            {
                "name": "Cleanup Salesperson",
                "login": "cleanup_salesperson@example.com",
                "email": "cleanup_salesperson@example.com",
                "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Cleanup Test Product",
                "type": "service",
                "list_price": 10.0,
            }
        )

    def _create_quotation(self, name, state="draft", date_order=None, partner=None, user=None, team=None):
        order = self.env["sale.order"].create(
            {
                "name": name,
                "partner_id": (partner or self.partner).id,
                "user_id": (user or self.salesperson).id,
                "team_id": (team or self.team).id,
                "date_order": date_order or fields.Datetime.now(),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "name": "Test line",
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                        },
                    )
                ],
            }
        )
        if state == "sent":
            order.write({"state": "sent"})
        elif state == "sale":
            order.action_confirm()
        elif state == "cancel":
            order.action_cancel()
        return order

    def _set_create_date(self, order, dt):
        self.env.cr.execute("UPDATE sale_order SET create_date=%s WHERE id=%s", (fields.Datetime.to_string(dt), order.id))
        self.env.invalidate_all()

    def _make_wizard(self, **vals):
        defaults = {
            "threshold_days": 30,
            "date_basis": "create_date",
        }
        defaults.update(vals)
        return self.env["ninassofts.stale.quotation.cleanup.wizard"].create(defaults)

    def test_preview_returns_only_stale_draft_sent(self):
        old_dt = fields.Datetime.now() - timedelta(days=45)
        recent_dt = fields.Datetime.now() - timedelta(days=5)

        old_draft = self._create_quotation("SQ-ST-OLD-DRAFT", state="draft")
        old_sent = self._create_quotation("SQ-ST-OLD-SENT", state="sent")
        recent_draft = self._create_quotation("SQ-ST-RECENT", state="draft")
        old_sale = self._create_quotation("SQ-ST-OLD-SALE", state="draft")
        old_sale.action_confirm()

        self._set_create_date(old_draft, old_dt)
        self._set_create_date(old_sent, old_dt)
        self._set_create_date(recent_draft, recent_dt)
        self._set_create_date(old_sale, old_dt)

        wizard = self._make_wizard(threshold_days=30, date_basis="create_date")
        wizard.action_compute_preview()

        preview_orders = wizard.line_ids.mapped("order_id")
        self.assertIn(old_draft, preview_orders)
        self.assertIn(old_sent, preview_orders)
        self.assertNotIn(recent_draft, preview_orders)
        self.assertNotIn(old_sale, preview_orders)
        self.assertTrue(all(order.state in ("draft", "sent") for order in preview_orders))

    def test_cancel_selected_only_and_server_side_safe(self):
        old_dt = fields.Datetime.now() - timedelta(days=60)
        to_cancel = self._create_quotation("SQ-ST-CANCEL-1", state="draft")
        to_keep_selected = self._create_quotation("SQ-ST-KEEP-1", state="sent")
        to_unselect = self._create_quotation("SQ-ST-UNSELECT-1", state="draft")
        for order in (to_cancel, to_keep_selected, to_unselect):
            self._set_create_date(order, old_dt)

        wizard = self._make_wizard(threshold_days=30, date_basis="create_date")
        wizard.action_compute_preview()

        line_cancel = wizard.line_ids.filtered(lambda l: l.order_id == to_cancel)
        line_keep = wizard.line_ids.filtered(lambda l: l.order_id == to_keep_selected)
        line_unselect = wizard.line_ids.filtered(lambda l: l.order_id == to_unselect)
        self.assertTrue(line_cancel and line_keep and line_unselect)

        line_unselect.selected = False
        # Simulate a risky change after preview: confirm one selected order.
        to_keep_selected.action_confirm()

        wizard.action_cancel_selected()

        self.assertEqual(to_cancel.state, "cancel")
        self.assertEqual(to_keep_selected.state, "sale")
        self.assertEqual(to_unselect.state, "draft")

        log = self.env["ninassofts.stale.quotation.cleanup.log"].search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.total_cancelled, 1)
        self.assertGreaterEqual(log.total_skipped, 1)
        self.assertIn("SQ-ST-CANCEL-1", log.order_names)
        self.assertIn("SQ-ST-KEEP-1", log.detail)

    def test_filters_and_export_csv(self):
        old_dt = fields.Datetime.now() - timedelta(days=40)
        other_salesperson = self.env["res.users"].create(
            {
                "name": "Other Salesperson",
                "login": "other_salesperson_cleanup@example.com",
                "email": "other_salesperson_cleanup@example.com",
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        other_team = self.env["crm.team"].create({"name": "Other Team"})

        match_order = self._create_quotation("SQ-ST-MATCH", state="draft", partner=self.partner, user=self.salesperson, team=self.team)
        other_user_order = self._create_quotation("SQ-ST-OTHER-USER", state="draft", user=other_salesperson)
        other_team_order = self._create_quotation("SQ-ST-OTHER-TEAM", state="draft", team=other_team)
        other_partner_order = self._create_quotation("SQ-ST-OTHER-PARTNER", state="draft", partner=self.partner_other)
        for order in (match_order, other_user_order, other_team_order, other_partner_order):
            self._set_create_date(order, old_dt)

        wizard = self._make_wizard(
            threshold_days=30,
            date_basis="create_date",
            user_id=self.salesperson.id,
            team_id=self.team.id,
            partner_id=self.partner.id,
        )
        wizard.action_compute_preview()

        preview_orders = wizard.line_ids.mapped("order_id")
        self.assertIn(match_order, preview_orders)
        self.assertNotIn(other_user_order, preview_orders)
        self.assertNotIn(other_team_order, preview_orders)
        self.assertNotIn(other_partner_order, preview_orders)

        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertTrue(wizard.csv_file)
        self.assertTrue(wizard.csv_filename)

    def test_does_not_touch_non_stale_on_apply(self):
        old_dt = fields.Datetime.now() - timedelta(days=40)
        recent_dt = fields.Datetime.now() - timedelta(days=2)
        old_order = self._create_quotation("SQ-ST-OLD-APPLY", state="draft")
        recent_order = self._create_quotation("SQ-ST-RECENT-APPLY", state="draft")
        self._set_create_date(old_order, old_dt)
        self._set_create_date(recent_order, recent_dt)

        wizard = self._make_wizard(threshold_days=30, date_basis="create_date")
        wizard.action_compute_preview()
        # Force-add a recent order line to simulate stale preview / tampering.
        self.env["ninassofts.stale.quotation.cleanup.wizard.line"].create(
            {"wizard_id": wizard.id, "order_id": recent_order.id, "selected": True}
        )

        wizard.action_cancel_selected()

        self.assertEqual(old_order.state, "cancel")
        self.assertEqual(recent_order.state, "draft")

    def test_cron_noop_without_threshold(self):
        old_dt = fields.Datetime.now() - timedelta(days=90)
        old_order = self._create_quotation("SQ-ST-CRON-NOOP", state="draft")
        self._set_create_date(old_order, old_dt)

        self.env["ir.config_parameter"].sudo().set_param("ninassofts_stale_quotation_cleanup.cron_threshold_days", "0")
        self.env["ninassofts.stale.quotation.cleanup.log"]._cron_cancel_stale_quotations()

        self.assertEqual(old_order.state, "draft")

    def test_cron_cancels_when_configured(self):
        old_dt = fields.Datetime.now() - timedelta(days=90)
        old_order = self._create_quotation("SQ-ST-CRON-OK", state="sent")
        recent_order = self._create_quotation("SQ-ST-CRON-RECENT", state="draft")
        self._set_create_date(old_order, old_dt)
        self._set_create_date(recent_order, fields.Datetime.now() - timedelta(days=2))

        self.env["ir.config_parameter"].sudo().set_param("ninassofts_stale_quotation_cleanup.cron_threshold_days", "30")
        self.env["ir.config_parameter"].sudo().set_param("ninassofts_stale_quotation_cleanup.cron_date_basis", "create_date")
        self.env["ninassofts.stale.quotation.cleanup.log"]._cron_cancel_stale_quotations()

        self.assertEqual(old_order.state, "cancel")
        self.assertEqual(recent_order.state, "draft")
