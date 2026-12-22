# -*- coding: utf-8 -*-
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestStaleFiscalPositionCleanup(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.FiscalPosition = cls.env["account.fiscal.position"]
        cls.Wizard = cls.env["ninassofts.stale.fiscal.position.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.fiscal.position.cleanup.log"]

        cls.fp_stale = cls.FiscalPosition.create({
            "name": "Stale Fiscal Position (Test)",
            "company_id": cls.company.id,
        })
        cls.fp_never_used = cls.FiscalPosition.create({
            "name": "Never Used Fiscal Position (Test)",
            "company_id": cls.company.id,
        })
        cls.fp_recent = cls.FiscalPosition.create({
            "name": "Recently Used Fiscal Position (Test)",
            "company_id": cls.company.id,
        })
        cls.fp_draft_only = cls.FiscalPosition.create({
            "name": "Draft Only Fiscal Position (Test)",
            "company_id": cls.company.id,
        })

        # Posted customer invoice using fp_recent with a recent date.
        recent_date = fields.Date.subtract(fields.Date.context_today(cls.env.user), days=5)
        cls.recent_invoice = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.partner_a.id,
            "invoice_date": recent_date,
            "date": recent_date,
            "fiscal_position_id": cls.fp_recent.id,
            "company_id": cls.company.id,
            "invoice_line_ids": [
                Command.create({
                    "name": "test line",
                    "quantity": 1.0,
                    "price_unit": 100.0,
                    "account_id": cls.company_data["default_account_revenue"].id,
                })
            ],
        })
        cls.recent_invoice.action_post()

        # Posted customer invoice using fp_stale with an old date.
        old_date = fields.Date.subtract(fields.Date.context_today(cls.env.user), days=800)
        cls.old_invoice = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.partner_a.id,
            "invoice_date": old_date,
            "date": old_date,
            "fiscal_position_id": cls.fp_stale.id,
            "company_id": cls.company.id,
            "invoice_line_ids": [
                Command.create({
                    "name": "test line old",
                    "quantity": 1.0,
                    "price_unit": 50.0,
                    "account_id": cls.company_data["default_account_revenue"].id,
                })
            ],
        })
        cls.old_invoice.action_post()

        # Draft move using fp_draft_only (must NOT count as usage).
        draft_date = fields.Date.subtract(fields.Date.context_today(cls.env.user), days=2)
        cls.draft_move = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.partner_a.id,
            "invoice_date": draft_date,
            "date": draft_date,
            "fiscal_position_id": cls.fp_draft_only.id,
            "company_id": cls.company.id,
            "invoice_line_ids": [
                Command.create({
                    "name": "draft line",
                    "quantity": 1.0,
                    "price_unit": 20.0,
                    "account_id": cls.company_data["default_account_revenue"].id,
                })
            ],
        })
        # intentionally left in draft

    def _make_wizard(self, **vals):
        defaults = {
            "threshold_days": 365,
            "company_id": self.company.id,
            "include_shared_positions": False,
            "include_never_used": True,
        }
        defaults.update(vals)
        return self.Wizard.create(defaults)

    def test_preview_finds_stale_and_never_used_and_excludes_recent(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()

        position_ids = set(wiz.line_ids.mapped("position_id").ids)
        self.assertIn(self.fp_stale.id, position_ids, "Stale fiscal position should be proposed")
        self.assertIn(
            self.fp_never_used.id,
            position_ids,
            "Never-used fiscal position should be proposed when option is enabled",
        )
        self.assertIn(
            self.fp_draft_only.id,
            position_ids,
            "Fiscal position used only on draft moves should be treated as never used (posted only)",
        )
        self.assertNotIn(
            self.fp_recent.id,
            position_ids,
            "Recently used fiscal position must NOT be proposed",
        )

        stale_line = wiz.line_ids.filtered(lambda l: l.position_id == self.fp_stale)
        self.assertTrue(stale_line.selected)
        self.assertTrue(stale_line.last_used_date)

        never_line = wiz.line_ids.filtered(lambda l: l.position_id == self.fp_never_used)
        self.assertFalse(never_line.last_used_date)

        log = self.Log.search([("action_type", "=", "preview")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.positions_found, len(wiz.line_ids))

    def test_preview_excludes_never_used_when_disabled(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=False)
        wiz.action_preview()
        position_ids = set(wiz.line_ids.mapped("position_id").ids)
        self.assertIn(self.fp_stale.id, position_ids)
        self.assertNotIn(self.fp_never_used.id, position_ids)
        self.assertNotIn(self.fp_draft_only.id, position_ids)
        self.assertNotIn(self.fp_recent.id, position_ids)

    def test_archive_selected_archives_stale_position_and_logs(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()
        # Only archive the stale one to keep assertion focused.
        for line in wiz.line_ids:
            line.selected = (line.position_id.id == self.fp_stale.id)
        result = wiz.action_archive_selected()

        self.assertFalse(self.fp_stale.active, "Stale fiscal position should be archived")
        self.assertTrue(self.fp_never_used.active, "Unselected never-used fiscal position should remain active")
        self.assertTrue(self.fp_recent.active, "Recent fiscal position should remain active")

        log = self.Log.search([("action_type", "=", "archive")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.positions_archived, 1)
        self.assertIn("Archived", (log.detail or ""))
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("type"), "ir.actions.client")

    def test_archive_rechecks_recent_usage_server_side(self):
        """A fiscal position that becomes recently used after preview must be skipped at archive."""
        position = self.FiscalPosition.create({
            "name": "Becomes Recent Fiscal Position (Test)",
            "company_id": self.company.id,
        })
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()
        line = wiz.line_ids.filtered(lambda l: l.position_id == position)
        self.assertTrue(line, "Fiscal position should appear in preview as never used")

        # Simulate recent usage after preview: create and post a recent invoice.
        recent_date = fields.Date.context_today(self.env.user)
        inv = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.partner_a.id,
            "invoice_date": recent_date,
            "date": recent_date,
            "fiscal_position_id": position.id,
            "company_id": self.company.id,
            "invoice_line_ids": [
                Command.create({
                    "name": "recent line",
                    "quantity": 1.0,
                    "price_unit": 10.0,
                    "account_id": self.company_data["default_account_revenue"].id,
                })
            ],
        })
        inv.action_post()

        # Select only this position and archive.
        for wiz_line in wiz.line_ids:
            wiz_line.selected = (wiz_line.position_id.id == position.id)
        wiz.action_archive_selected()

        self.assertTrue(position.active, "Recently used fiscal position must NOT be archived")
        log = self.Log.search([("action_type", "=", "archive")], limit=1, order="id desc")
        self.assertEqual(log.positions_archived, 0)
        self.assertIn("Skipped", (log.detail or ""))

    def test_non_admin_cannot_preview(self):
        user = self.env["res.users"].create({
            "name": "Test User No Admin",
            "login": "test_no_admin_stale_fp",
            "email": "test_no_admin_stale_fp@example.com",
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        wiz = self._make_wizard().with_user(user)
        with self.assertRaises(UserError):
            wiz.action_preview()
