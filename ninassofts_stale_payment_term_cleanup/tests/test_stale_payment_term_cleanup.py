# -*- coding: utf-8 -*-
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestStalePaymentTermCleanup(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.PaymentTerm = cls.env["account.payment.term"]
        cls.Wizard = cls.env["ninassofts.stale.payment.term.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.payment.term.cleanup.log"]

        cls.term_stale = cls.PaymentTerm.create({
            "name": "Stale Term (Test)",
            "company_id": cls.company.id,
        })
        cls.term_never_used = cls.PaymentTerm.create({
            "name": "Never Used Term (Test)",
            "company_id": cls.company.id,
        })
        cls.term_recent = cls.PaymentTerm.create({
            "name": "Recently Used Term (Test)",
            "company_id": cls.company.id,
        })

        # Create a posted customer invoice using term_recent with a recent date.
        recent_date = fields.Date.subtract(fields.Date.context_today(cls.env.user), days=5)
        cls.recent_invoice = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.partner_a.id,
            "invoice_date": recent_date,
            "date": recent_date,
            "invoice_payment_term_id": cls.term_recent.id,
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

        # Create a posted customer invoice using term_stale with an old date.
        old_date = fields.Date.subtract(fields.Date.context_today(cls.env.user), days=800)
        cls.old_invoice = cls.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": cls.partner_a.id,
            "invoice_date": old_date,
            "date": old_date,
            "invoice_payment_term_id": cls.term_stale.id,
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

    def _make_wizard(self, **vals):
        defaults = {
            "threshold_days": 365,
            "company_id": self.company.id,
            "include_shared_terms": False,
            "include_never_used": True,
        }
        defaults.update(vals)
        return self.Wizard.create(defaults)

    def test_preview_finds_stale_and_never_used_and_excludes_recent(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()

        term_ids = set(wiz.line_ids.mapped("term_id").ids)
        self.assertIn(self.term_stale.id, term_ids, "Stale term should be proposed")
        self.assertIn(self.term_never_used.id, term_ids, "Never-used term should be proposed when option is enabled")
        self.assertNotIn(self.term_recent.id, term_ids, "Recently used term must NOT be proposed")

        stale_line = wiz.line_ids.filtered(lambda l: l.term_id == self.term_stale)
        self.assertTrue(stale_line.selected)
        self.assertTrue(stale_line.last_used_date)

        never_line = wiz.line_ids.filtered(lambda l: l.term_id == self.term_never_used)
        self.assertFalse(never_line.last_used_date)

        log = self.Log.search([("action_type", "=", "preview")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.terms_found, len(wiz.line_ids))

    def test_preview_excludes_never_used_when_disabled(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=False)
        wiz.action_preview()
        term_ids = set(wiz.line_ids.mapped("term_id").ids)
        self.assertIn(self.term_stale.id, term_ids)
        self.assertNotIn(self.term_never_used.id, term_ids)
        self.assertNotIn(self.term_recent.id, term_ids)

    def test_archive_selected_archives_stale_term_and_logs(self):
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()
        # Only archive the stale one to keep assertion focused.
        for line in wiz.line_ids:
            line.selected = (line.term_id.id == self.term_stale.id)
        result = wiz.action_archive_selected()

        self.assertFalse(self.term_stale.active, "Stale term should be archived")
        self.assertTrue(self.term_never_used.active, "Unselected never-used term should remain active")
        self.assertTrue(self.term_recent.active, "Recent term should remain active")

        log = self.Log.search([("action_type", "=", "archive")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.terms_archived, 1)
        self.assertIn("Archived", (log.detail or ""))
        self.assertIsInstance(result, dict)
        self.assertEqual(result.get("type"), "ir.actions.client")

    def test_archive_rechecks_recent_usage_server_side(self):
        """A term that becomes recently used after preview must be skipped at archive."""
        # Make a term that looks stale now.
        term = self.PaymentTerm.create({
            "name": "Becomes Recent (Test)",
            "company_id": self.company.id,
        })
        wiz = self._make_wizard(threshold_days=365, include_never_used=True)
        wiz.action_preview()
        line = wiz.line_ids.filtered(lambda l: l.term_id == term)
        self.assertTrue(line, "Term should appear in preview as never used")

        # Simulate recent usage after preview: create and post a recent invoice.
        recent_date = fields.Date.context_today(self.env.user)
        inv = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.partner_a.id,
            "invoice_date": recent_date,
            "date": recent_date,
            "invoice_payment_term_id": term.id,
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

        # Select only this term and archive.
        for l in wiz.line_ids:
            l.selected = (l.term_id.id == term.id)
        wiz.action_archive_selected()

        self.assertTrue(term.active, "Recently used term must NOT be archived")
        log = self.Log.search([("action_type", "=", "archive")], limit=1, order="id desc")
        self.assertEqual(log.terms_archived, 0)
        self.assertIn("Skipped", (log.detail or ""))

    def test_non_admin_cannot_preview(self):
        # Create a non-system user.
        # TODO(20.0): confirm res.users group field name in Odoo 20 source.
        # Odoo 18 uses groups_id; Odoo 19+ renamed to group_ids in core models.
        # Using group_ids for the 20.0 target (best-effort).
        user = self.env["res.users"].create({
            "name": "Test User No Admin",
            "login": "test_no_admin_stale_pt",
            "email": "test_no_admin_stale_pt@example.com",
            "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        wiz = self._make_wizard().with_user(user)
        with self.assertRaises(UserError):
            wiz.action_preview()
