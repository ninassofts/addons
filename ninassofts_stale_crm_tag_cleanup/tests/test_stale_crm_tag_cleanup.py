from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleCrmTagCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["crm.tag"]
        cls.Lead = cls.env["crm.lead"]
        cls.Wizard = cls.env["ninassofts.stale.crm.tag.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.crm.tag.cleanup.log"]

        cls.tag_unused = cls.Tag.create({"name": "Unused Tag Test"})
        cls.tag_used = cls.Tag.create({"name": "Used Tag Test"})
        cls.lead = cls.Lead.create(
            {
                "name": "Test Lead",
                "tag_ids": [(6, 0, [cls.tag_used.id])],
            }
        )

    def _run_scan(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_preview_finds_unused_and_excludes_used(self):
        wizard = self._run_scan()
        tag_ids = set(wizard.line_ids.mapped("tag_id").ids)

        self.assertIn(self.tag_unused.id, tag_ids)
        self.assertNotIn(self.tag_used.id, tag_ids)

        unused_line = wizard.line_ids.filtered(lambda l: l.tag_id.id == self.tag_unused.id)
        self.assertEqual(len(unused_line), 1)
        self.assertEqual(unused_line.lead_count, 0)
        self.assertTrue(unused_line.selected)

    def test_cleanup_is_safe_and_rechecks_links(self):
        wizard = self._run_scan()
        unused_line = wizard.line_ids.filtered(lambda l: l.tag_id.id == self.tag_unused.id)
        used_line = wizard.line_ids.filtered(lambda l: l.tag_id.id == self.tag_used.id)
        self.assertTrue(unused_line)
        self.assertFalse(used_line)

        # Only process the target line to keep the test isolated.
        wizard.line_ids.write({"selected": False})
        unused_line.selected = True

        # Simulate a race: link the "unused" tag before cleanup.
        self.lead.write({"tag_ids": [(4, self.tag_unused.id)]})
        wizard.action_cleanup_selected()

        unused_line.invalidate_recordset()
        self.assertEqual(unused_line.action_taken, "skipped")
        self.assertTrue(self.tag_unused.exists())
        self.assertIn(self.tag_unused.id, self.lead.tag_ids.ids)

    def test_cleanup_unused_tag_archives_or_unlinks(self):
        wizard = self._run_scan()
        unused_line = wizard.line_ids.filtered(lambda l: l.tag_id.id == self.tag_unused.id)
        self.assertTrue(unused_line)

        # Only process the target line to keep the test isolated.
        wizard.line_ids.write({"selected": False})
        unused_line.selected = True

        wizard.action_cleanup_selected()
        unused_line.invalidate_recordset()

        if "active" in self.Tag._fields:
            self.assertTrue(self.tag_unused.exists())
            self.assertFalse(self.tag_unused.active)
            self.assertEqual(unused_line.action_taken, "archived")
        else:
            self.assertFalse(self.tag_unused.exists())
            self.assertEqual(unused_line.action_taken, "unlinked")

        # Used tag must remain untouched.
        self.assertTrue(self.tag_used.exists())
        self.assertIn(self.tag_used.id, self.lead.tag_ids.ids)

        log = self.Log.search([], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertGreaterEqual(log.cleaned_count, 1)
