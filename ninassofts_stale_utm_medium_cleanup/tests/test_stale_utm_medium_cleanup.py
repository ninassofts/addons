from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleUtmMediumCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Medium = cls.env["utm.medium"]
        cls.Wizard = cls.env["ninassofts.stale.utm.medium.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.utm.medium.cleanup.log"]

    def _find_writable_reference(self):
        """Find an existing record with a medium_id field to simulate a real reference."""
        for model_name, field_name in self.Log._get_medium_reference_fields():
            model = self.env.get(model_name)
            if model is None or not model._auto:
                continue
            if field_name not in model._fields:
                continue
            record = model.search([], limit=1)
            if record:
                return record, field_name
        return None, None

    def test_preview_finds_unused_medium(self):
        medium = self.Medium.create({"name": "NinaSofts Test Unused Medium"})
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line = wizard.line_ids.filtered(lambda l: l.medium_id == medium)
        self.assertTrue(line, "Unused medium should appear in dry-run preview.")
        self.assertTrue(line.eligible)
        self.assertEqual(line.reference_count, 0)

    def test_preview_excludes_used_medium(self):
        medium = self.Medium.create({"name": "NinaSofts Test Used Medium"})
        record, field_name = self._find_writable_reference()
        if not record:
            self.skipTest("No writable record with a utm.medium Many2one field found in this database.")

        record.write({field_name: medium.id})
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line = wizard.line_ids.filtered(lambda l: l.medium_id == medium)
        self.assertFalse(line, "Used medium must not be listed as eligible for cleanup.")

    def test_cleanup_safe_archive_or_unlink(self):
        medium = self.Medium.create({"name": "NinaSofts Test Cleanup Medium"})
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.medium_id == medium)
        self.assertTrue(line)

        wizard.action_cleanup_selected()

        if "active" in medium._fields:
            self.assertFalse(medium.active, "Unused medium should be archived when active field exists.")
            action = "archive"
        else:
            self.assertFalse(medium.exists(), "Unused medium should be deleted when no active field exists.")
            action = "unlink"

        log = self.Log.search([("medium_name", "=", "NinaSofts Test Cleanup Medium")], limit=1)
        self.assertTrue(log, "Cleanup action should be logged.")
        self.assertEqual(log.result, "done")
        self.assertEqual(log.action_taken, action)

    def test_cleanup_skips_when_reference_appears(self):
        medium = self.Medium.create({"name": "NinaSofts Test Race Medium"})
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.medium_id == medium)
        self.assertTrue(line)

        record, field_name = self._find_writable_reference()
        if not record:
            self.skipTest("No writable record with a utm.medium Many2one field found in this database.")

        # Simulate reference appearing between scan and cleanup.
        record.write({field_name: medium.id})
        wizard.action_cleanup_selected()

        # Medium must still exist and remain active (if active field exists).
        self.assertTrue(medium.exists(), "Referenced medium must not be deleted.")
        if "active" in medium._fields:
            self.assertTrue(medium.active, "Referenced medium must not be archived.")

        log = self.Log.search([("medium_name", "=", "NinaSofts Test Race Medium")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.result, "skipped")
        self.assertEqual(log.action_taken, "skip")
