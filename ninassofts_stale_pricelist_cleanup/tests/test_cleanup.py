from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStalePricelistCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id
        cls.partner = cls.env["res.partner"].create({"name": "SPC Test Partner"})

        cls.pricelist_stale = cls.env["product.pricelist"].create(
            {
                "name": "SPC Stale Pricelist",
                "currency_id": cls.currency.id,
                "company_id": cls.company.id,
            }
        )
        cls.pricelist_recent = cls.env["product.pricelist"].create(
            {
                "name": "SPC Recent Pricelist",
                "currency_id": cls.currency.id,
                "company_id": cls.company.id,
            }
        )
        cls.pricelist_never_used = cls.env["product.pricelist"].create(
            {
                "name": "SPC Never Used Pricelist",
                "currency_id": cls.currency.id,
                "company_id": cls.company.id,
            }
        )
        cls.pricelist_other_currency = cls.env["product.pricelist"].create(
            {
                "name": "SPC Other Currency Pricelist",
                "currency_id": cls._get_other_currency().id,
                "company_id": cls.company.id,
            }
        )

        cls.sale_order_model = cls.env["sale.order"]
        cls.so_old = cls.sale_order_model.create(
            {
                "partner_id": cls.partner.id,
                "pricelist_id": cls.pricelist_stale.id,
                "company_id": cls.company.id,
            }
        )
        cls.so_recent = cls.sale_order_model.create(
            {
                "partner_id": cls.partner.id,
                "pricelist_id": cls.pricelist_recent.id,
                "company_id": cls.company.id,
            }
        )
        cls.so_other_currency_old = cls.sale_order_model.create(
            {
                "partner_id": cls.partner.id,
                "pricelist_id": cls.pricelist_other_currency.id,
                "company_id": cls.company.id,
            }
        )

        old_date = fields.Datetime.now() - timedelta(days=400)
        recent_date = fields.Datetime.now() - timedelta(days=5)
        # Force confirmed state/date_order for deterministic tests.
        # TODO(20.0): Confirm 'sale' is still the confirmed order state on Odoo 20
        # and that date_order is writable/stored as expected in tests.
        cls.env.cr.execute(
            "UPDATE sale_order SET state=%s, date_order=%s WHERE id IN %s",
            ("sale", old_date, (cls.so_old.id, cls.so_other_currency_old.id)),
        )
        cls.env.cr.execute(
            "UPDATE sale_order SET state=%s, date_order=%s WHERE id=%s",
            ("sale", recent_date, cls.so_recent.id),
        )
        cls.sale_order_model.invalidate_model(["state", "date_order"])

    @classmethod
    def _get_other_currency(cls):
        currency = cls.env["res.currency"].search(
            [("id", "!=", cls.company.currency_id.id), ("active", "in", [True, False])],
            limit=1,
        )
        if not currency:
            currency = cls.env["res.currency"].create(
                {
                    "name": "TSC",
                    "symbol": "T",
                    "rounding": 0.01,
                    "decimal_places": 2,
                    "position": "after",
                    "currency_unit_label": "Test",
                    "currency_subunit_label": "Cent",
                }
            )
            currency.active = True
        return currency

    def _create_wizard(self, **vals):
        defaults = {
            "threshold_days": 180,
            "include_never_used": True,
            "currency_id": False,
            "company_id": self.company.id,
        }
        defaults.update(vals)
        return self.env["ninassofts.stale.pricelist.cleanup.wizard"].create(defaults)

    def test_preview_finds_stale_and_never_used_and_excludes_recent(self):
        wizard = self._create_wizard()
        wizard.action_preview()

        pricelists = wizard.line_ids.mapped("pricelist_id")
        self.assertIn(self.pricelist_stale, pricelists)
        self.assertIn(self.pricelist_never_used, pricelists)
        self.assertIn(self.pricelist_other_currency, pricelists)
        self.assertNotIn(self.pricelist_recent, pricelists)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.candidate_count, len(pricelists))

    def test_preview_can_exclude_never_used(self):
        wizard = self._create_wizard(include_never_used=False)
        wizard.action_preview()

        pricelists = wizard.line_ids.mapped("pricelist_id")
        self.assertIn(self.pricelist_stale, pricelists)
        self.assertNotIn(self.pricelist_never_used, pricelists)
        self.assertNotIn(self.pricelist_recent, pricelists)

    def test_currency_filter(self):
        wizard = self._create_wizard(currency_id=self.currency.id)
        wizard.action_preview()

        pricelists = wizard.line_ids.mapped("pricelist_id")
        self.assertIn(self.pricelist_stale, pricelists)
        self.assertIn(self.pricelist_never_used, pricelists)
        self.assertNotIn(self.pricelist_other_currency, pricelists)

    def test_archive_selected_archives_only_selected(self):
        wizard = self._create_wizard(include_never_used=False)
        wizard.action_preview()

        stale_line = wizard.line_ids.filtered(lambda l: l.pricelist_id == self.pricelist_stale)
        self.assertTrue(stale_line)
        stale_line.selected = True

        # No other stale candidates expected here (never_used excluded, recent excluded).
        other_lines = wizard.line_ids.filtered(lambda l: l.pricelist_id != self.pricelist_stale)
        for line in other_lines:
            line.selected = False

        wizard.action_archive_selected()

        self.assertFalse(self.pricelist_stale.active)
        self.assertTrue(self.pricelist_recent.active)
        self.assertTrue(self.pricelist_never_used.active)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.archived_count, 1)

    def test_archive_server_side_recheck_skips_recently_used_pricelist(self):
        wizard = self._create_wizard(include_never_used=False)
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.pricelist_id == self.pricelist_stale)
        self.assertTrue(line)
        line.selected = True

        # Simulate a recent confirmed sale order after preview.
        recent_date = fields.Datetime.now()
        self.env.cr.execute(
            "UPDATE sale_order SET state=%s, date_order=%s WHERE id=%s",
            ("sale", recent_date, self.so_old.id),
        )
        self.sale_order_model.invalidate_model(["state", "date_order"])

        wizard.action_archive_selected()

        self.assertTrue(self.pricelist_stale.active)
        self.assertEqual(wizard.log_id.archived_count, 0)

    def test_export_csv_requires_preview(self):
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_export_csv()
