from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleAnalyticAccountCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.plan = cls.env["account.analytic.plan"].create(
            {
                "name": "Test Cleanup Plan",
                "default_applicability": "optional",
            }
        )
        cls.AnalyticAccount = cls.env["account.analytic.account"]
        cls.AnalyticLine = cls.env["account.analytic.line"]
        cls.Wizard = cls.env["ninassofts.stale.analytic.account.cleanup.wizard"]

    def _create_account(self, name, **vals):
        data = {
            "name": name,
            "plan_id": self.plan.id,
        }
        if "company_id" in self.AnalyticAccount._fields:
            data["company_id"] = self.company.id
        data.update(vals)
        return self.AnalyticAccount.create(data)

    def _create_line(self, account, date, **vals):
        data = {
            "name": "Test line",
            "account_id": account.id,
            "date": date,
            "amount": 10.0,
        }
        if "company_id" in self.AnalyticLine._fields:
            data["company_id"] = self.company.id
        data.update(vals)
        return self.AnalyticLine.create(data)

    def _run_preview(self, **vals):
        wizard_vals = {
            "threshold_days": 365,
            "include_never_used": True,
            "company_id": self.company.id,
        }
        wizard_vals.update(vals)
        wizard = self.Wizard.create(wizard_vals)
        wizard.action_preview()
        return wizard

    def test_preview_finds_stale_and_never_used_excludes_recent(self):
        today = fields.Date.context_today(self.env.user)
        stale_account = self._create_account("Stale Account")
        never_used_account = self._create_account("Never Used Account")
        recent_account = self._create_account("Recent Account")

        self._create_line(stale_account, today - timedelta(days=400))
        self._create_line(recent_account, today - timedelta(days=10))

        wizard = self._run_preview(threshold_days=365, include_never_used=True)

        account_ids = set(wizard.line_ids.mapped("account_id").ids)
        self.assertIn(stale_account.id, account_ids)
        self.assertIn(never_used_account.id, account_ids)
        self.assertNotIn(recent_account.id, account_ids)

        stale_line = wizard.line_ids.filtered(lambda l: l.account_id == stale_account)
        never_line = wizard.line_ids.filtered(lambda l: l.account_id == never_used_account)
        self.assertEqual(stale_line.reason, "stale")
        self.assertEqual(never_line.reason, "never_used")
        self.assertTrue(stale_line.selected)
        self.assertTrue(never_line.selected)

    def test_preview_excludes_never_used_when_option_disabled(self):
        today = fields.Date.context_today(self.env.user)
        stale_account = self._create_account("Stale Account 2")
        never_used_account = self._create_account("Never Used Account 2")
        self._create_line(stale_account, today - timedelta(days=500))

        wizard = self._run_preview(threshold_days=365, include_never_used=False)

        account_ids = set(wizard.line_ids.mapped("account_id").ids)
        self.assertIn(stale_account.id, account_ids)
        self.assertNotIn(never_used_account.id, account_ids)

    def test_archive_selected_archives_and_creates_log(self):
        today = fields.Date.context_today(self.env.user)
        stale_account = self._create_account("Archive Me")
        self._create_line(stale_account, today - timedelta(days=400))

        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        line = wizard.line_ids.filtered(lambda l: l.account_id == stale_account)
        self.assertTrue(line)

        wizard.action_archive_selected()

        self.assertFalse(stale_account.active)
        log = self.env["ninassofts.stale.analytic.account.cleanup.log"].search([], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.archived_count, 1)
        self.assertEqual(log.company_id.id, self.company.id)
        self.assertIn("Archive Me", log.detail)

    def test_server_side_recheck_blocks_recently_used_account(self):
        today = fields.Date.context_today(self.env.user)
        account = self._create_account("Race Condition Account")
        self._create_line(account, today - timedelta(days=400))

        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        line = wizard.line_ids.filtered(lambda l: l.account_id == account)
        self.assertTrue(line)

        # Simulate activity happening after preview but before archive.
        self._create_line(account, today)

        wizard.action_archive_selected()

        self.assertTrue(account.active, "Account with recent activity must not be archived")
        log = self.env["ninassofts.stale.analytic.account.cleanup.log"].search([], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.archived_count, 0)
        self.assertEqual(log.skipped_count, 1)
        self.assertIn("Skipped accounts", log.detail)

    def test_export_csv_requires_preview(self):
        wizard = self.Wizard.create(
            {
                "threshold_days": 365,
                "include_never_used": True,
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(UserError):
            wizard.action_export_csv()

    def test_export_csv_returns_download_action(self):
        self._create_account("Never Used For CSV")
        wizard = self._run_preview(threshold_days=365, include_never_used=True)
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        attachment = self.env["ir.attachment"].search(
            [("res_model", "=", wizard._name), ("res_id", "=", wizard.id)],
            limit=1,
            order="id desc",
        )
        self.assertTrue(attachment)
        self.assertEqual(attachment.mimetype, "text/csv")
