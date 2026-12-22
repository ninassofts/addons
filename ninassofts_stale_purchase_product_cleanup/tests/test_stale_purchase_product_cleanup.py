# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

# TODO 20.0 (best-effort port from 18.0):
# - Validate product.template type values ('consu') and purchase flow fields on Odoo 20.
# - Validate purchase.order.button_confirm() behavior and date fields on Odoo 20.
# - Validate /web/content download URL behavior if Apps Store/runtime expectations changed.


@tagged("post_install", "-at_install")
class TestStalePurchaseProductCleanup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.partner = cls.env["res.partner"].create({"name": "Stale Cleanup Vendor"})
        cls.category = cls.env["product.category"].create({"name": "Stale Cleanup Category"})
        cls.other_category = cls.env["product.category"].create({"name": "Other Category"})

        cls.product_never_purchased = cls.env["product.template"].create({
            "name": "Never Purchased Product",
            "type": "consu",
            "purchase_ok": True,
            "categ_id": cls.category.id,
            "default_code": "STALE-NEVER",
        })
        cls.product_recent = cls.env["product.template"].create({
            "name": "Recently Purchased Product",
            "type": "consu",
            "purchase_ok": True,
            "categ_id": cls.category.id,
            "default_code": "STALE-RECENT",
        })
        cls.product_old = cls.env["product.template"].create({
            "name": "Old Purchased Product",
            "type": "consu",
            "purchase_ok": True,
            "categ_id": cls.category.id,
            "default_code": "STALE-OLD",
        })
        cls.product_other_category = cls.env["product.template"].create({
            "name": "Other Category Product",
            "type": "consu",
            "purchase_ok": True,
            "categ_id": cls.other_category.id,
            "default_code": "STALE-OTHER-CAT",
        })
        cls.product_not_purchasable = cls.env["product.template"].create({
            "name": "Not Purchasable",
            "type": "consu",
            "purchase_ok": False,
            "categ_id": cls.category.id,
            "default_code": "STALE-NOPO",
        })

    def _create_confirmed_purchase(self, template, date_dt):
        """Create and confirm a purchase order for a product template."""
        product = template.product_variant_id
        order = self.env["purchase.order"].create({
            "partner_id": self.partner.id,
            "date_order": date_dt,
            "order_line": [
                Command.create({
                    "name": product.display_name,
                    "product_id": product.id,
                    "product_qty": 1.0,
                    "product_uom": product.uom_po_id.id,
                    "price_unit": 10.0,
                    "date_planned": date_dt,
                })
            ],
        })
        order.button_confirm()
        # Force dates for deterministic tests (date_approve is set on confirm).
        order.write({
            "date_approve": date_dt,
            "date_order": date_dt,
        })
        return order

    def _create_wizard(self, **vals):
        defaults = {
            "threshold_days": 365,
            "include_never_purchased": True,
        }
        defaults.update(vals)
        return self.env["ninassofts.stale.purchase.product.cleanup.wizard"].create(defaults)

    def test_preview_finds_never_purchased_and_old_and_excludes_recent(self):
        now = fields.Datetime.now()
        self._create_confirmed_purchase(self.product_recent, now - timedelta(days=10))
        self._create_confirmed_purchase(self.product_old, now - timedelta(days=500))

        wizard = self._create_wizard(threshold_days=365, include_never_purchased=True)
        wizard.action_preview()

        candidate_templates = wizard.line_ids.mapped("product_tmpl_id")
        self.assertIn(self.product_never_purchased, candidate_templates)
        self.assertIn(self.product_old, candidate_templates)
        self.assertNotIn(self.product_recent, candidate_templates)
        self.assertNotIn(self.product_not_purchasable, candidate_templates)
        self.assertTrue(wizard.preview_done)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.status, "preview")
        self.assertEqual(wizard.log_id.candidate_count, len(wizard.line_ids))

    def test_preview_respects_category_and_never_purchased_option(self):
        wizard = self._create_wizard(
            threshold_days=365,
            include_never_purchased=False,
            categ_id=self.category.id,
        )
        wizard.action_preview()
        candidate_templates = wizard.line_ids.mapped("product_tmpl_id")
        # No confirmed purchases for category products, but never-purchased is disabled.
        self.assertNotIn(self.product_never_purchased, candidate_templates)
        self.assertNotIn(self.product_other_category, candidate_templates)

    def test_archive_selected_archives_and_server_side_recheck_excludes_recent(self):
        now = fields.Datetime.now()
        self._create_confirmed_purchase(self.product_recent, now - timedelta(days=10))

        wizard = self._create_wizard(threshold_days=365, include_never_purchased=True)
        wizard.action_preview()

        # Simulate a recent purchase happening after preview for a previously stale product.
        stale_line = wizard.line_ids.filtered(lambda l: l.product_tmpl_id == self.product_never_purchased)
        self.assertTrue(stale_line)
        self._create_confirmed_purchase(self.product_never_purchased, now - timedelta(days=1))

        # Select both the (now recently purchased) product and the old/never-purchased other one.
        old_line = wizard.line_ids.filtered(lambda l: l.product_tmpl_id == self.product_old)
        self.assertTrue(old_line)
        wizard.line_ids.write({"selected": False})
        (stale_line + old_line).write({"selected": True})

        wizard.action_archive_selected()

        self.product_old.invalidate_recordset(["active"])
        self.product_never_purchased.invalidate_recordset(["active"])
        self.product_recent.invalidate_recordset(["active"])
        self.assertFalse(self.product_old.active)
        self.assertTrue(self.product_never_purchased.active, "Recently purchased product must not be archived")
        self.assertTrue(self.product_recent.active)
        self.assertEqual(wizard.log_id.status, "done")
        self.assertEqual(wizard.log_id.archived_count, 1)

    def test_archive_requires_preview(self):
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_archive_selected()

    def test_export_csv_returns_attachment_action(self):
        wizard = self._create_wizard(threshold_days=365, include_never_purchased=True)
        wizard.action_preview()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        attachment = self.env["ir.attachment"].search([
            ("res_model", "=", wizard._name),
            ("res_id", "=", wizard.id),
            ("mimetype", "=", "text/csv"),
        ], limit=1)
        self.assertTrue(attachment)
        self.assertTrue(attachment.datas)
