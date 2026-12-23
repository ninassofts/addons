# -*- coding: utf-8 -*-
import base64

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleAnalyticPlanCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Plan = cls.env["account.analytic.plan"]
        cls.Account = cls.env["account.analytic.account"]
        cls.Wizard = cls.env["ninassofts.stale.analytic.plan.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.analytic.plan.cleanup.log"]

    def test_unused_plan_detected_and_used_plan_excluded(self):
        stale_plan = self.Plan.create({"name": "Stale Test Plan"})
        used_plan = self.Plan.create({"name": "Used Test Plan"})
        self.Account.create({
            "name": "Test Analytic Account",
            "plan_id": used_plan.id,
        })

        wizard = self.Wizard.create({})
        stale_line = wizard.line_ids.filtered(lambda l: l.plan_id == stale_plan)
        used_line = wizard.line_ids.filtered(lambda l: l.plan_id == used_plan)

        self.assertTrue(stale_line, "Stale plan should appear in scan results.")
        self.assertTrue(stale_line.is_stale)
        self.assertEqual(stale_line.reference_count, 0)
        self.assertTrue(stale_line.selected)

        self.assertTrue(used_line, "Used plan should appear in scan results.")
        self.assertFalse(used_line.is_stale)
        self.assertFalse(used_line.selected)
        self.assertGreater(used_line.reference_count, 0)
        self.assertIn("account.analytic.account", used_line.reference_summary)

    def test_cleanup_archives_or_deletes_unused_plan(self):
        stale_plan = self.Plan.create({"name": "Cleanup Test Plan"})
        wizard = self.Wizard.create({})
        line = wizard.line_ids.filtered(lambda l: l.plan_id == stale_plan)
        self.assertTrue(line.is_stale)
        self.assertTrue(line.selected)

        wizard.action_cleanup_selected()

        if "active" in stale_plan._fields:
            stale_plan.invalidate_recordset()
            self.assertTrue(stale_plan.exists())
            self.assertFalse(stale_plan.active)
            log = self.Log.search([
                ("plan_id_snapshot", "=", stale_plan.id),
                ("action", "=", "archived"),
            ], limit=1, order="id desc")
            self.assertTrue(log)
        else:
            self.assertFalse(stale_plan.exists())
            log = self.Log.search([
                ("plan_name", "=", "Cleanup Test Plan"),
                ("action", "=", "deleted"),
            ], limit=1, order="id desc")
            self.assertTrue(log)

    def test_used_plan_is_not_cleaned_even_if_selected(self):
        used_plan = self.Plan.create({"name": "Keep Me Plan"})
        self.Account.create({
            "name": "Linked Account",
            "plan_id": used_plan.id,
        })
        wizard = self.Wizard.create({})
        line = wizard.line_ids.filtered(lambda l: l.plan_id == used_plan)
        self.assertFalse(line.is_stale)

        # Force selection to verify server-side recheck.
        line.selected = True
        wizard.action_cleanup_selected()

        self.assertTrue(used_plan.exists())
        if "active" in used_plan._fields:
            self.assertTrue(used_plan.active)

        log = self.Log.search([
            ("plan_id_snapshot", "=", used_plan.id),
            ("action", "=", "skipped"),
        ], limit=1, order="id desc")
        self.assertTrue(log, "A skipped log entry should be created for referenced plans.")

    def test_export_csv(self):
        self.Plan.create({"name": "CSV Plan"})
        wizard = self.Wizard.create({})
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertTrue(wizard.export_file)
        self.assertTrue(wizard.export_filename.endswith(".csv"))
        content = base64.b64decode(wizard.export_file).decode("utf-8")
        self.assertIn("Plan Name", content)
        self.assertIn("CSV Plan", content)

    def test_non_admin_cannot_open_wizard(self):
        user = self.env["res.users"].create({
            "name": "No Admin",
            "login": "no_admin_stale_plan_cleanup",
            "email": "no_admin@example.com",
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        with self.assertRaises(AccessError):
            self.Wizard.with_user(user).create({})

    def test_cron_cleans_only_stale_plans(self):
        stale_plan = self.Plan.create({"name": "Cron Stale Plan"})
        used_plan = self.Plan.create({"name": "Cron Used Plan"})
        self.Account.create({
            "name": "Cron Linked Account",
            "plan_id": used_plan.id,
        })

        self.Log.cron_cleanup_stale_analytic_plans()

        self.assertTrue(used_plan.exists())
        if "active" in used_plan._fields:
            self.assertTrue(used_plan.active)

        if "active" in stale_plan._fields:
            stale_plan.invalidate_recordset()
            self.assertTrue(stale_plan.exists())
            self.assertFalse(stale_plan.active)
            log = self.Log.search([
                ("plan_id_snapshot", "=", stale_plan.id),
                ("action", "=", "archived"),
            ], limit=1, order="id desc")
            self.assertTrue(log)
        else:
            self.assertFalse(stale_plan.exists())
            log = self.Log.search([
                ("plan_name", "=", "Cron Stale Plan"),
                ("action", "=", "deleted"),
            ], limit=1, order="id desc")
            self.assertTrue(log)

