from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDormantCustomerCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]
        cls.SaleOrder = cls.env["sale.order"]
        cls.Wizard = cls.env["ninassofts.dormant.customer.cleanup.wizard"]
        cls.Users = cls.env["res.users"]

        cls.company = cls.env.company
        cls.salesperson = cls.env.ref("base.user_admin")
        cls.other_country = cls.env.ref("base.be")
        cls.us_country = cls.env.ref("base.us")

        cls.product = cls.env["product.product"].create(
            {
                "name": "Dormant Cleanup Test Service",
                "type": "service",
                "list_price": 10.0,
            }
        )

        cls.dormant_partner = cls.Partner.create(
            {
                "name": "Dormant Customer",
                "customer_rank": 1,
                "user_id": cls.salesperson.id,
                "country_id": cls.us_country.id,
            }
        )
        cls.recent_partner = cls.Partner.create(
            {
                "name": "Recent Customer",
                "customer_rank": 1,
                "user_id": cls.salesperson.id,
                "country_id": cls.us_country.id,
            }
        )
        cls.open_quote_partner = cls.Partner.create(
            {
                "name": "Open Quote Customer",
                "customer_rank": 1,
                "user_id": cls.salesperson.id,
                "country_id": cls.us_country.id,
            }
        )
        cls.other_country_partner = cls.Partner.create(
            {
                "name": "Other Country Dormant",
                "customer_rank": 1,
                "user_id": cls.salesperson.id,
                "country_id": cls.other_country.id,
            }
        )
        cls.no_customer_rank_partner = cls.Partner.create(
            {
                "name": "Not A Customer",
                "customer_rank": 0,
                "user_id": cls.salesperson.id,
                "country_id": cls.us_country.id,
            }
        )

        # Partner linked to an internal user must be excluded by default.
        cls.user_linked_partner = cls.Partner.create(
            {
                "name": "User Linked Customer",
                "customer_rank": 1,
                "user_id": cls.salesperson.id,
                "country_id": cls.us_country.id,
            }
        )
        cls.linked_user = cls.Users.create(
            {
                "name": "Linked Cleanup User",
                "login": "linked_cleanup_user@example.com",
                "email": "linked_cleanup_user@example.com",
                "partner_id": cls.user_linked_partner.id,
                "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )

        cls._create_confirmed_order(cls.recent_partner, days_ago=10)
        cls._create_open_quotation(cls.open_quote_partner, days_ago=400)

    @classmethod
    def _create_confirmed_order(cls, partner, days_ago):
        order = cls.SaleOrder.create(
            {
                "partner_id": partner.id,
                "date_order": fields.Datetime.now() - timedelta(days=days_ago),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "name": cls.product.name,
                            "product_uom_qty": 1.0,
                            "price_unit": 10.0,
                        },
                    )
                ],
            }
        )
        order.action_confirm()
        # Force date_order for deterministic checks (some flows may update it).
        order.write({"date_order": fields.Datetime.now() - timedelta(days=days_ago)})
        return order

    @classmethod
    def _create_open_quotation(cls, partner, days_ago):
        return cls.SaleOrder.create(
            {
                "partner_id": partner.id,
                "date_order": fields.Datetime.now() - timedelta(days=days_ago),
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "name": cls.product.name,
                            "product_uom_qty": 1.0,
                            "price_unit": 10.0,
                        },
                    )
                ],
            }
        )

    def _run_preview(self, **vals):
        wizard = self.Wizard.create(vals)
        wizard.action_preview()
        return wizard

    def test_preview_finds_dormant_customer_and_applies_filters(self):
        wizard = self._run_preview(
            threshold_days=365,
            salesperson_id=self.salesperson.id,
            country_id=self.us_country.id,
            exclude_user_partners=True,
            exclude_open_quotations=True,
        )
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertIn(self.dormant_partner.id, partner_ids)
        self.assertNotIn(self.recent_partner.id, partner_ids)
        self.assertNotIn(self.open_quote_partner.id, partner_ids)
        self.assertNotIn(self.user_linked_partner.id, partner_ids)
        self.assertNotIn(self.other_country_partner.id, partner_ids)
        self.assertNotIn(self.no_customer_rank_partner.id, partner_ids)

    def test_preview_can_include_user_linked_when_option_disabled(self):
        wizard = self._run_preview(
            threshold_days=365,
            salesperson_id=self.salesperson.id,
            country_id=self.us_country.id,
            exclude_user_partners=False,
            exclude_open_quotations=True,
        )
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertIn(self.user_linked_partner.id, partner_ids)

    def test_preview_excludes_open_quotation_when_option_enabled(self):
        wizard = self._run_preview(
            threshold_days=365,
            salesperson_id=self.salesperson.id,
            country_id=self.us_country.id,
            exclude_user_partners=True,
            exclude_open_quotations=True,
        )
        partner_ids = set(wizard.line_ids.mapped("partner_id").ids)
        self.assertNotIn(self.open_quote_partner.id, partner_ids)

        wizard_include_open = self._run_preview(
            threshold_days=365,
            salesperson_id=self.salesperson.id,
            country_id=self.us_country.id,
            exclude_user_partners=True,
            exclude_open_quotations=False,
        )
        partner_ids_include = set(wizard_include_open.line_ids.mapped("partner_id").ids)
        self.assertIn(self.open_quote_partner.id, partner_ids_include)

    def test_archive_selected_archives_only_safe_partners(self):
        wizard = self._run_preview(
            threshold_days=365,
            salesperson_id=self.salesperson.id,
            country_id=self.us_country.id,
            exclude_user_partners=True,
            exclude_open_quotations=True,
        )
        self.assertIn(self.dormant_partner, wizard.line_ids.mapped("partner_id"))

        # Make one selected line unsafe after preview to verify server-side recheck.
        unsafe_partner = self.Partner.create(
            {
                "name": "Becomes Recent",
                "customer_rank": 1,
                "user_id": self.salesperson.id,
                "country_id": self.us_country.id,
            }
        )
        wizard.write(
            {
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "selected": True,
                            "partner_id": unsafe_partner.id,
                            "open_quotation_count": 0,
                        },
                    )
                ]
            }
        )
        self._create_confirmed_order(unsafe_partner, days_ago=5)

        action = wizard.action_archive_selected()
        self.assertEqual(action.get("type"), "ir.actions.client")

        self.assertFalse(self.dormant_partner.active)
        self.assertTrue(unsafe_partner.active)

        log = self.env["ninassofts.dormant.customer.cleanup.log"].search([], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.archived_count, 1)
        self.assertIn(self.dormant_partner, log.partner_ids)
        self.assertNotIn(unsafe_partner, log.partner_ids)

    def test_export_csv_requires_preview(self):
        wizard = self.Wizard.create(
            {
                "threshold_days": 365,
                "exclude_user_partners": True,
                "exclude_open_quotations": True,
            }
        )
        with self.assertRaises(UserError):
            wizard.action_export_csv()
