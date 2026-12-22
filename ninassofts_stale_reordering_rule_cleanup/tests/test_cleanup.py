from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


# TODO(Odoo 20.0): Validate test fixtures on real Odoo 20 runtime.
# - product.product fields: 	ype/is_storable semantics may differ in 20.
# - stock.warehouse.orderpoint fields and action_archive availability.
# - invalidate_model signature/behavior.


@tagged("post_install", "-at_install")
class TestStaleReorderingRuleCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.location = cls.warehouse.lot_stock_id
        cls.category = cls.env["product.category"].create({"name": "SRRC Test Category"})
        cls.product_stale = cls.env["product.product"].create(
            {
                "name": "SRRC Stale Product",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.category.id,
            }
        )
        cls.product_recent = cls.env["product.product"].create(
            {
                "name": "SRRC Recent Product",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.category.id,
            }
        )
        cls.product_nonzero = cls.env["product.product"].create(
            {
                "name": "SRRC Non Zero Product",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.category.id,
            }
        )
        cls.orderpoint_model = cls.env["stock.warehouse.orderpoint"]
        cls.stale_orderpoint = cls.orderpoint_model.create(
            {
                "product_id": cls.product_stale.id,
                "location_id": cls.location.id,
                "product_min_qty": 0.0,
                "product_max_qty": 0.0,
            }
        )
        cls.recent_orderpoint = cls.orderpoint_model.create(
            {
                "product_id": cls.product_recent.id,
                "location_id": cls.location.id,
                "product_min_qty": 0.0,
                "product_max_qty": 0.0,
            }
        )
        cls.nonzero_orderpoint = cls.orderpoint_model.create(
            {
                "product_id": cls.product_nonzero.id,
                "location_id": cls.location.id,
                "product_min_qty": 1.0,
                "product_max_qty": 2.0,
            }
        )
        # Force stale dates in DB (write_date/create_date are readonly at ORM level).
        old_date = fields.Datetime.now() - timedelta(days=400)
        recent_date = fields.Datetime.now() - timedelta(days=5)
        cls.env.cr.execute(
            "UPDATE stock_warehouse_orderpoint SET create_date=%s, write_date=%s WHERE id IN %s",
            (old_date, old_date, (cls.stale_orderpoint.id, cls.nonzero_orderpoint.id)),
        )
        cls.env.cr.execute(
            "UPDATE stock_warehouse_orderpoint SET create_date=%s, write_date=%s WHERE id=%s",
            (recent_date, recent_date, cls.recent_orderpoint.id),
        )
        cls.orderpoint_model.invalidate_model(["create_date", "write_date"])

    def _create_wizard(self, **vals):
        defaults = {
            "threshold_days": 180,
            "include_zero_rules_only": True,
            "warehouse_id": self.warehouse.id,
            "location_id": self.location.id,
            "categ_id": self.category.id,
            "company_id": self.company.id,
        }
        defaults.update(vals)
        return self.env["ninassofts.stale.reordering.rule.cleanup.wizard"].create(defaults)

    def test_preview_finds_stale_and_excludes_recent(self):
        wizard = self._create_wizard()
        wizard.action_preview()

        line_orderpoints = wizard.line_ids.mapped("orderpoint_id")
        self.assertIn(self.stale_orderpoint, line_orderpoints)
        self.assertNotIn(self.recent_orderpoint, line_orderpoints)
        # zero-only filter excludes nonzero stale rule
        self.assertNotIn(self.nonzero_orderpoint, line_orderpoints)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.candidate_count, 1)

    def test_preview_can_include_nonzero_stale_rules(self):
        wizard = self._create_wizard(include_zero_rules_only=False)
        wizard.action_preview()

        line_orderpoints = wizard.line_ids.mapped("orderpoint_id")
        self.assertIn(self.stale_orderpoint, line_orderpoints)
        self.assertIn(self.nonzero_orderpoint, line_orderpoints)
        self.assertNotIn(self.recent_orderpoint, line_orderpoints)

    def test_archive_selected_archives_only_selected(self):
        wizard = self._create_wizard(include_zero_rules_only=False)
        wizard.action_preview()

        stale_line = wizard.line_ids.filtered(lambda l: l.orderpoint_id == self.stale_orderpoint)
        nonzero_line = wizard.line_ids.filtered(lambda l: l.orderpoint_id == self.nonzero_orderpoint)
        self.assertTrue(stale_line)
        self.assertTrue(nonzero_line)

        stale_line.selected = True
        nonzero_line.selected = False
        wizard.action_archive_selected()

        self.assertFalse(self.stale_orderpoint.active)
        self.assertTrue(self.nonzero_orderpoint.active)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.archived_count, 1)

    def test_archive_server_side_recheck_skips_recently_updated_rule(self):
        wizard = self._create_wizard()
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.orderpoint_id == self.stale_orderpoint)
        self.assertTrue(line)

        # Make it "recent" after preview to simulate race / stale selection.
        recent_date = fields.Datetime.now()
        self.env.cr.execute(
            "UPDATE stock_warehouse_orderpoint SET write_date=%s WHERE id=%s",
            (recent_date, self.stale_orderpoint.id),
        )
        self.orderpoint_model.invalidate_model(["write_date"])

        wizard.action_archive_selected()
        self.assertTrue(self.stale_orderpoint.active)
        self.assertEqual(wizard.log_id.archived_count, 0)

    def test_export_csv_requires_preview(self):
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_export_csv()
