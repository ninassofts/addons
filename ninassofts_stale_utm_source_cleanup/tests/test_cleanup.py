from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleUtmSourceCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Source = cls.env["utm.source"].with_context(active_test=False)
        cls.Wizard = cls.env["ninassofts.stale.utm.source.cleanup.wizard"]

    def _run_preview(self):
        wizard = self.Wizard.create({})
        wizard.action_preview()
        return wizard

    def test_preview_finds_unused_source(self):
        source = self.Source.create({"name": "NinasSofts Unused Source Test"})
        wizard = self._run_preview()

        line = wizard.line_ids.filtered(lambda l: l.source_id.id == source.id)
        self.assertTrue(line, "Unused source should appear in dry-run preview.")
        self.assertEqual(line.cleanup_state, "candidate")
        self.assertEqual(line.reference_count, 0)
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.action_type, "dry_run")

    def test_cleanup_unlinks_unused_source_without_active_field(self):
        source = self.Source.create({"name": "NinasSofts Cleanup Delete Test"})
        wizard = self._run_preview()
        line = wizard.line_ids.filtered(lambda l: l.source_id.id == source.id)
        self.assertTrue(line)

        # Only clean the target line to keep the test isolated.
        wizard.line_ids.filtered(lambda l: l.id != line.id).write({"selected": False})
        wizard.action_cleanup_selected()

        self.assertFalse(source.exists(), "Unused source should be deleted when no active field exists.")
        self.assertEqual(line.cleanup_state, "cleaned")
        self.assertTrue(wizard.log_id)
        self.assertEqual(wizard.log_id.action_type, "cleanup")
        self.assertEqual(wizard.log_id.cleaned_count, 1)

    def test_cleanup_skips_source_when_reference_detected_on_recheck(self):
        source = self.Source.create({"name": "NinasSofts Used Source Recheck Test"})
        wizard = self._run_preview()
        line = wizard.line_ids.filtered(lambda l: l.source_id.id == source.id)
        self.assertTrue(line)

        wizard.line_ids.filtered(lambda l: l.id != line.id).write({"selected": False})

        original_collect = wizard._collect_source_references

        def fake_collect(source_ids):
            # Simulate a linked record discovered during server-side recheck.
            if source.id in source_ids:
                return {sid: ({"fake.model": 1} if sid == source.id else {}) for sid in source_ids}
            return original_collect(source_ids)

        wizard._collect_source_references = fake_collect
        try:
            wizard.action_cleanup_selected()
        finally:
            wizard._collect_source_references = original_collect

        self.assertTrue(source.exists(), "Referenced source must not be deleted/archived.")
        self.assertEqual(line.cleanup_state, "skipped")
        self.assertEqual(line.reference_count, 1)
        self.assertIn("fake.model=1", line.reference_details)
        self.assertEqual(wizard.cleaned_count, 0)
        self.assertEqual(wizard.skipped_count, 1)

    def test_preview_excludes_used_source(self):
        used = self.Source.create({"name": "NinasSofts Used Source Preview Test"})
        unused = self.Source.create({"name": "NinasSofts Unused Source Preview Test"})
        wizard = self.Wizard.create({})

        original_collect = wizard._collect_source_references

        def fake_collect(source_ids):
            result = {sid: {} for sid in source_ids}
            if used.id in result:
                result[used.id] = {"crm.lead": 2}
            return result

        wizard._collect_source_references = fake_collect
        try:
            wizard.action_preview()
        finally:
            wizard._collect_source_references = original_collect

        used_line = wizard.line_ids.filtered(lambda l: l.source_id.id == used.id)
        unused_line = wizard.line_ids.filtered(lambda l: l.source_id.id == unused.id)
        self.assertFalse(used_line, "Used source must not be proposed as stale candidate.")
        self.assertTrue(unused_line, "Unused source must be proposed as stale candidate.")