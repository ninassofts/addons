import base64

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleCrmLostReasonCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reason = cls.env["crm.lost.reason"].with_context(active_test=False)
        cls.Lead = cls.env["crm.lead"].with_context(active_test=False)
        cls.Wizard = cls.env["ninassofts.stale.crm.lost.reason.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.crm.lost.reason.cleanup.log"]

        cls.reason_unused = cls.Reason.create({"name": "Unused Reason Test"})
        cls.reason_used = cls.Reason.create({"name": "Used Reason Test"})
        cls.lead = cls.Lead.create(
            {
                "name": "Test Lead With Lost Reason",
                "lost_reason_id": cls.reason_used.id,
            }
        )

    def _new_wizard(self):
        return self.Wizard.create({})

    def test_scan_finds_unused_and_excludes_used(self):
        wizard = self._new_wizard()
        wizard.action_scan()

        self.assertTrue(wizard.scanned)
        reason_ids = wizard.line_ids.mapped("reason_id").ids
        self.assertIn(self.reason_unused.id, reason_ids)
        self.assertNotIn(self.reason_used.id, reason_ids)

        unused_line = wizard.line_ids.filtered(lambda l: l.reason_id == self.reason_unused)
        self.assertEqual(len(unused_line), 1)
        self.assertEqual(unused_line.lead_count, 0)
        self.assertTrue(unused_line.selected)

    def test_cleanup_archives_unused_reason_when_active_field_exists(self):
        wizard = self._new_wizard()
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.reason_id == self.reason_unused)
        self.assertTrue(line)

        # Ensure only the target line is selected.
        wizard.line_ids.write({"selected": False})
        line.selected = True

        wizard.action_cleanup_selected()

        reason = self.Reason.browse(self.reason_unused.id)
        self.assertTrue(reason.exists())
        if "active" in reason._fields:
            self.assertFalse(reason.active)
            action = "archive"
        else:
            # Fallback for schemas without active field.
            action = "unlink"
        log = self.Log.search([("reason_name", "=", self.reason_unused.display_name)], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertIn(log.action_taken, (action, "skipped"))

    def test_cleanup_skips_reason_when_linked_lead_appears_after_scan(self):
        # Create a reason that looks unused at scan time.
        reason = self.Reason.create({"name": "Race Condition Reason Test"})
        wizard = self._new_wizard()
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.reason_id == reason)
        self.assertTrue(line)

        # Simulate a lead linked after scan (server-side recheck must catch this).
        self.Lead.create({"name": "Late Linked Lead", "lost_reason_id": reason.id})

        wizard.line_ids.write({"selected": False})
        line.selected = True
        wizard.action_cleanup_selected()

        reason = self.Reason.browse(reason.id)
        self.assertTrue(reason.exists())
        if "active" in reason._fields:
            self.assertTrue(reason.active)

        log = self.Log.search([("reason_id", "=", reason.id), ("action_taken", "=", "skipped")], limit=1)
        self.assertTrue(log)

    def test_export_csv(self):
        wizard = self._new_wizard()
        wizard.action_scan()
        wizard.action_export_csv()
        self.assertTrue(wizard.export_file)
        self.assertTrue(wizard.export_filename.endswith(".csv"))
        content = base64.b64decode(wizard.export_file).decode("utf-8-sig")
        self.assertIn("Reason Name", content)
        self.assertIn(self.reason_unused.display_name, content)

    def test_cron_cleans_only_unused(self):
        # Prepare a fresh unused reason for cron.
        reason = self.Reason.create({"name": "Cron Unused Reason Test"})
        self.Wizard.cron_cleanup_unused_lost_reasons()

        reason = self.Reason.browse(reason.id)
        if "active" in self.Reason._fields:
            self.assertTrue(reason.exists())
            self.assertFalse(reason.active)
        else:
            self.assertFalse(reason.exists())

        # Used reason must remain untouched.
        used = self.Reason.browse(self.reason_used.id)
        self.assertTrue(used.exists())
        if "active" in used._fields:
            self.assertTrue(used.active)

    def test_archived_linked_lead_still_counts_as_linked(self):
        reason = self.Reason.create({"name": "Reason With Archived Lead"})
        lead = self.Lead.create({"name": "Archived Lost Lead", "lost_reason_id": reason.id, "active": False})

        wizard = self._new_wizard()
        wizard.action_scan()
        reason_ids = wizard.line_ids.mapped("reason_id").ids
        self.assertNotIn(reason.id, reason_ids)

        # Direct cleanup attempt must also skip.
        wizard.line_ids = [(0, 0, {
            "reason_id": reason.id,
            "reason_name": reason.display_name,
            "lead_count": 0,
            "suggested_action": "archive" if "active" in self.Reason._fields else "unlink",
            "is_active": True,
            "selected": True,
        })]
        wizard.scanned = True
        wizard.action_cleanup_selected()
        self.assertTrue(self.Reason.browse(reason.id).exists())
        self.assertTrue(self.Lead.browse(lead.id).exists())

    def test_non_admin_cannot_scan(self):
        user = self.env["res.users"].create(
            {
                "name": "CRM User",
                "login": "crm_user_stale_cleanup_test",
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        wizard = self._new_wizard().with_user(user)
        with self.assertRaises(AccessError):
            wizard.action_scan()
