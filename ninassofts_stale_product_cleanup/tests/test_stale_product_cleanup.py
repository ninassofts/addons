# -*- coding: utf-8 -*-

# TODO(20.0): Best-effort port from 18.0. Verify against Odoo 20.0 source:
# - ORM/API signatures, field names, cron/view schema, action_archive behavior.


from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleProductCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Stale Cleanup Partner"})
        cls.categ_a = cls.env["product.category"].create({"name": "Cleanup Cat A"})
        cls.categ_b = cls.env["product.category"].create({"name": "Cleanup Cat B"})

        cls.product_never_sold = cls.env["product.template"].create({
            "name": "Never Sold Product",
            "type": "consu",
            "sale_ok": True,
            "categ_id": cls.categ_a.id,
            "list_price": 10.0,
        })
        cls.product_recent = cls.env["product.template"].create({
            "name": "Recently Sold Product",
            "type": "consu",
            "sale_ok": True,
            "categ_id": cls.categ_a.id,
            "list_price": 20.0,
        })
        cls.product_old = cls.env["product.template"].create({
            "name": "Old Sold Product",
            "type": "consu",
            "sale_ok": True,
            "categ_id": cls.categ_b.id,
            "list_price": 30.0,
        })
        cls.product_not_saleable = cls.env["product.template"].create({
            "name": "Not Saleable Product",
            "type": "consu",
            "sale_ok": False,
            "categ_id": cls.categ_a.id,
            "list_price": 40.0,
        })

        cls._create_confirmed_sale(product_tmpl=cls.product_recent, days_ago=5)
        cls._create_confirmed_sale(product_tmpl=cls.product_old, days_ago=400)

    @classmethod
    def _create_confirmed_sale(cls, product_tmpl, days_ago):
        order = cls.env["sale.order"].create({
            "partner_id": cls.partner.id,
            "date_order": fields.Datetime.now() - timedelta(days=days_ago),
            "order_line": [
                (0, 0, {
                    "name": product_tmpl.name,
                    "product_id": product_tmpl.product_variant_id.id,
                    "product_uom_qty": 1.0,
                    "price_unit": 10.0,
                })
            ],
        })
        order.action_confirm()
        # Force date_order for deterministic stale threshold checks.
        order.write({"date_order": fields.Datetime.now() - timedelta(days=days_ago)})
        return order

    def _run_preview(self, **vals):
        wizard = self.env["ninassofts.stale.product.cleanup.wizard"].create(vals)
        wizard.action_preview()
        return wizard

    def test_preview_finds_never_sold_and_excludes_recent(self):
        wizard = self._run_preview(
            threshold_days=180,
            include_never_sold=True,
            exclude_if_recent_quotation=False,
        )
        tmpl_ids = set(wizard.line_ids.mapped("product_tmpl_id").ids)

        self.assertIn(self.product_never_sold.id, tmpl_ids)
        self.assertIn(self.product_old.id, tmpl_ids)
        self.assertNotIn(self.product_recent.id, tmpl_ids)
        self.assertNotIn(self.product_not_saleable.id, tmpl_ids)

    def test_preview_category_filter_and_never_sold_option(self):
        wizard = self._run_preview(
            threshold_days=180,
            categ_id=self.categ_a.id,
            include_never_sold=False,
            exclude_if_recent_quotation=False,
        )
        tmpl_ids = set(wizard.line_ids.mapped("product_tmpl_id").ids)

        # Never sold is excluded by option; old sold is in categ_b.
        self.assertNotIn(self.product_never_sold.id, tmpl_ids)
        self.assertNotIn(self.product_old.id, tmpl_ids)
        self.assertNotIn(self.product_recent.id, tmpl_ids)

    def test_archive_selected_archives_and_logs(self):
        wizard = self._run_preview(
            threshold_days=180,
            include_never_sold=True,
            exclude_if_recent_quotation=False,
        )
        line = wizard.line_ids.filtered(lambda l: l.product_tmpl_id == self.product_never_sold)
        self.assertTrue(line)
        wizard.line_ids.filtered(lambda l: l.product_tmpl_id != self.product_never_sold).write({"selected": False})

        action = wizard.action_archive_selected()
        self.assertEqual(action.get("res_model"), "ninassofts.stale.product.cleanup.log")

        self.product_never_sold.invalidate_recordset(["active"])
        self.assertFalse(self.product_never_sold.active)

        log = self.env["ninassofts.stale.product.cleanup.log"].browse(action["res_id"])
        self.assertTrue(log.exists())
        self.assertEqual(log.archived_count, 1)
        self.assertTrue(log.line_ids.filtered(
            lambda l: l.product_tmpl_id == self.product_never_sold and l.action_taken == "archived"
        ))

    def test_server_side_recheck_blocks_recent_sale(self):
        wizard = self._run_preview(
            threshold_days=180,
            include_never_sold=True,
            exclude_if_recent_quotation=False,
        )
        line = wizard.line_ids.filtered(lambda l: l.product_tmpl_id == self.product_never_sold)
        self.assertTrue(line)
        wizard.line_ids.write({"selected": False})
        line.selected = True

        # Create a recent confirmed sale after preview; archive must skip.
        self._create_confirmed_sale(product_tmpl=self.product_never_sold, days_ago=1)
        action = wizard.action_archive_selected()

        self.product_never_sold.invalidate_recordset(["active"])
        self.assertTrue(self.product_never_sold.active)

        log = self.env["ninassofts.stale.product.cleanup.log"].browse(action["res_id"])
        self.assertEqual(log.archived_count, 0)
        self.assertTrue(log.line_ids.filtered(
            lambda l: l.product_tmpl_id == self.product_never_sold and l.action_taken == "skipped"
        ))
