from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleLeadCleanup(TransactionCase):
    """Best-effort port from 18.0 to 20.0.

    TODO(20.0): run on a real Odoo 20 runtime and verify:
    - crm.lead field names/behavior (date_last_stage_update, type, stage_id.is_won)
    - invalidate_all()/invalidate_recordset() API
    - res.users create defaults/groups in test context
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["crm.team"].create({"name": "Test Sales Team"})
        cls.salesperson = cls.env["res.users"].create(
            {
                "name": "Test Salesperson",
                "login": "test_stale_cleanup_salesperson",
                "email": "test_stale_cleanup_salesperson@example.com",
                "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.stage_open = cls.env["crm.stage"].create({"name": "Open Test", "sequence": 10})
        cls.stage_won = cls.env["crm.stage"].create(
            {"name": "Won Test", "sequence": 20, "is_won": True}
        )

        old_date = fields.Datetime.now() - timedelta(days=120)
        recent_date = fields.Datetime.now() - timedelta(days=5)

        cls.lead_stale = cls.env["crm.lead"].create(
            {
                "name": "Stale Lead",
                "type": "opportunity",
                "team_id": cls.team.id,
                "user_id": cls.salesperson.id,
                "stage_id": cls.stage_open.id,
                "active": True,
            }
        )
        cls.lead_won_old = cls.env["crm.lead"].create(
            {
                "name": "Won Old Lead",
                "type": "opportunity",
                "team_id": cls.team.id,
                "user_id": cls.salesperson.id,
                "stage_id": cls.stage_won.id,
                "active": True,
            }
        )
        cls.lead_recent = cls.env["crm.lead"].create(
            {
                "name": "Recent Lead",
                "type": "opportunity",
                "team_id": cls.team.id,
                "user_id": cls.salesperson.id,
                "stage_id": cls.stage_open.id,
                "active": True,
            }
        )

        # Force dates for deterministic tests.
        cls.env.cr.execute(
            "UPDATE crm_lead SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (old_date, old_date, old_date, cls.lead_stale.id),
        )
        cls.env.cr.execute(
            "UPDATE crm_lead SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (old_date, old_date, old_date, cls.lead_won_old.id),
        )
        cls.env.cr.execute(
            "UPDATE crm_lead SET create_date=%s, write_date=%s, date_last_stage_update=%s WHERE id=%s",
            (recent_date, recent_date, recent_date, cls.lead_recent.id),
        )
        cls.env.invalidate_all()

    def _create_wizard(self, **vals):
        base_vals = {
            "threshold_days": 90,
            "date_basis": "date_last_stage_update",
            "lead_type": "both",
            "team_id": self.team.id,
        }
        base_vals.update(vals)
        return self.env["ninassofts.stale.lead.cleanup.wizard"].create(base_vals)

    def test_preview_is_dry_run_and_excludes_won(self):
        wizard = self._create_wizard()
        wizard.action_preview()

        lead_ids = set(wizard.line_ids.mapped("lead_id").ids)
        self.assertIn(self.lead_stale.id, lead_ids)
        self.assertNotIn(self.lead_won_old.id, lead_ids)
        self.assertNotIn(self.lead_recent.id, lead_ids)

        # Dry run: no lead was archived.
        self.assertTrue(self.lead_stale.active)
        self.assertTrue(self.lead_won_old.active)
        self.assertTrue(self.lead_recent.active)

    def test_archive_selected_archives_only_eligible(self):
        wizard = self._create_wizard()
        wizard.action_preview()
        wizard.action_archive_selected()

        self.lead_stale.invalidate_recordset()
        self.lead_won_old.invalidate_recordset()
        self.lead_recent.invalidate_recordset()

        self.assertFalse(self.lead_stale.active, "Stale non-won lead should be archived")
        self.assertTrue(self.lead_won_old.active, "Won lead must never be archived")
        self.assertTrue(self.lead_recent.active, "Recent lead must not be archived")

        log = self.env["ninassofts.stale.lead.cleanup.log"].search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.status, "done")
        self.assertEqual(log.archived_count, 1)
        self.assertGreaterEqual(log.total_found, 1)

    def test_server_side_recheck_skips_won_lead(self):
        wizard = self._create_wizard()
        wizard.action_preview()

        # Simulate a lead becoming won after preview.
        self.lead_stale.stage_id = self.stage_won.id
        wizard.action_archive_selected()

        self.lead_stale.invalidate_recordset()
        self.assertTrue(self.lead_stale.active, "Lead that became won must be skipped")

        log = self.env["ninassofts.stale.lead.cleanup.log"].search([], limit=1, order="id desc")
        self.assertEqual(log.archived_count, 0)

    def test_preview_required_before_archive(self):
        wizard = self._create_wizard()
        with self.assertRaises(UserError):
            wizard.action_archive_selected()
