# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleStockRouteCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.other_company = cls.env["res.company"].create({"name": "Other Company"})
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Route = cls.env["stock.route"]
        cls.Wizard = cls.env["ninassofts.stale.stock.route.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.stock.route.cleanup.log"]

    def _set_route_dates(self, route, dt):
        # write_date/create_date are automatic; force them for deterministic tests.
        self.env.cr.execute(
            "UPDATE stock_route SET write_date=%s, create_date=%s WHERE id=%s",
            (fields.Datetime.to_string(dt), fields.Datetime.to_string(dt), route.id),
        )
        route.invalidate_recordset(["write_date", "create_date"])

    def _create_route(self, name, company=None, with_rule=False, with_product=False):
        route = self.Route.create(
            {
                "name": name,
                "company_id": company.id if company else False,
            }
        )
        if with_rule:
            warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
            if not warehouse:
                warehouse = self.env["stock.warehouse"].create(
                    {
                        "name": "WH Test",
                        "code": "WHT",
                        "company_id": self.company.id,
                    }
                )
            location_src = warehouse.lot_stock_id
            location_dest = warehouse.lot_stock_id
            self.env["stock.rule"].create(
                {
                    "name": "Rule %s" % name,
                    "action": "pull",
                    "route_id": route.id,
                    "location_src_id": location_src.id,
                    "location_dest_id": location_dest.id,
                    "picking_type_id": warehouse.in_type_id.id,
                    "company_id": self.company.id,
                }
            )
        if with_product:
            self.env["product.template"].create(
                {
                    "name": "Product %s" % name,
                    "type": "consu",
                    "route_ids": [(4, route.id)],
                    "company_id": self.company.id,
                }
            )
        return route

    def test_preview_finds_stale_route_and_excludes_recent(self):
        old_dt = fields.Datetime.now() - timedelta(days=400)
        recent_dt = fields.Datetime.now() - timedelta(days=5)

        stale_route = self._create_route("Stale Route", company=self.company)
        recent_route = self._create_route("Recent Route", company=self.company)
        self._set_route_dates(stale_route, old_dt)
        self._set_route_dates(recent_route, recent_dt)

        wizard = self.Wizard.create(
            {
                "threshold_days": 180,
                "company_id": self.company.id,
                "include_shared_routes": False,
                "exclude_with_rules": True,
                "exclude_with_products": True,
            }
        )
        wizard.action_preview()

        route_ids = wizard.line_ids.mapped("route_id").ids
        self.assertIn(stale_route.id, route_ids)
        self.assertNotIn(recent_route.id, route_ids)
        log = self.Log.search([("action_type", "=", "preview")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.routes_archived, 0)

    def test_preview_excludes_routes_with_rules_or_products_when_enabled(self):
        old_dt = fields.Datetime.now() - timedelta(days=400)
        route_with_rule = self._create_route("Rule Route", company=self.company, with_rule=True)
        route_with_product = self._create_route("Product Route", company=self.company, with_product=True)
        plain_stale = self._create_route("Plain Stale Route", company=self.company)
        for route in (route_with_rule, route_with_product, plain_stale):
            self._set_route_dates(route, old_dt)

        wizard = self.Wizard.create(
            {
                "threshold_days": 180,
                "company_id": self.company.id,
                "exclude_with_rules": True,
                "exclude_with_products": True,
            }
        )
        wizard.action_preview()
        route_ids = wizard.line_ids.mapped("route_id").ids
        self.assertNotIn(route_with_rule.id, route_ids)
        self.assertNotIn(route_with_product.id, route_ids)
        self.assertIn(plain_stale.id, route_ids)

    def test_archive_selected_archives_stale_route_with_server_recheck(self):
        old_dt = fields.Datetime.now() - timedelta(days=400)
        recent_dt = fields.Datetime.now() - timedelta(days=2)
        stale_route = self._create_route("Archive Me", company=self.company)
        recent_route = self._create_route("Do Not Archive", company=self.company)
        self._set_route_dates(stale_route, old_dt)
        self._set_route_dates(recent_route, recent_dt)

        wizard = self.Wizard.create(
            {
                "threshold_days": 180,
                "company_id": self.company.id,
                "exclude_with_rules": True,
                "exclude_with_products": True,
            }
        )
        wizard.action_preview()
        # Force-include recent route in selection to verify server-side recheck blocks it.
        if recent_route.id not in wizard.line_ids.mapped("route_id").ids:
            wizard.write(
                {
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "route_id": recent_route.id,
                                "route_name": recent_route.name,
                                "company_id": recent_route.company_id.id,
                                "route_write_date": recent_route.write_date,
                                "route_create_date": recent_route.create_date,
                                "selected": True,
                                "reason": "Forced for test",
                            },
                        )
                    ]
                }
            )

        wizard.action_archive_selected()

        self.assertFalse(stale_route.active)
        self.assertTrue(recent_route.active)
        archive_log = self.Log.search([("action_type", "=", "archive")], limit=1, order="id desc")
        self.assertTrue(archive_log)
        self.assertEqual(archive_log.routes_archived, 1)
        self.assertIn("Archived routes:", archive_log.detail)
        self.assertIn("Do Not Archive", archive_log.detail)

    def test_threshold_must_be_positive(self):
        wizard = self.Wizard.create({"threshold_days": 0})
        with self.assertRaises(UserError):
            wizard._check_threshold_days()
