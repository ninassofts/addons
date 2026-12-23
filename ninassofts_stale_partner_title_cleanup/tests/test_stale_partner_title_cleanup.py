import base64

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStalePartnerTitleCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Title = cls.env["res.partner.title"]
        cls.Partner = cls.env["res.partner"]
        cls.Wizard = cls.env["ninassofts.stale.partner.title.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.partner.title.cleanup.log"]

        cls.unused_title = cls.Title.create({"name": "Unused Title X", "shortcut": "UTX"})
        cls.used_title = cls.Title.create({"name": "Used Title X", "shortcut": "UTY"})
        cls.partner = cls.Partner.create(
            {
                "name": "Title Cleanup Test Partner",
                "title": cls.used_title.id,
            }
        )

    def _run_scan(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_scan_finds_unused_and_excludes_used(self):
        wizard = self._run_scan()
        title_ids = set(wizard.line_ids.mapped("title_id").ids)
        self.assertIn(self.unused_title.id, title_ids)
        self.assertNotIn(self.used_title.id, title_ids)
        lines = wizard.line_ids.filtered(lambda l: l.title_id == self.unused_title)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.linked_records, 0)
        self.assertTrue(lines.selected)
        self.assertEqual(lines.status, "candidate")

    def test_cleanup_removes_unused_title_safely(self):
        wizard = self._run_scan()
        line = wizard.line_ids.filtered(lambda l: l.title_id == self.unused_title)
        self.assertTrue(line)
        # Keep only the unused title selected to avoid cleaning unrelated demo data.
        wizard.line_ids.filtered(lambda l: l.title_id != self.unused_title).write(
            {"selected": False}
        )
        wizard.action_cleanup_selected()

        if "active" in self.unused_title._fields:
            self.assertTrue(self.unused_title.exists())
            self.assertFalse(self.unused_title.active)
            self.assertEqual(line.status, "archived")
        else:
            self.assertFalse(self.unused_title.exists())
            self.assertEqual(line.status, "deleted")

        self.assertTrue(self.used_title.exists())
        log = self.Log.search([("action_mode", "=", "cleanup")], limit=1)
        self.assertTrue(log)
        self.assertEqual(log.error_count, 0)

    def test_cleanup_skips_title_when_link_appears_before_recheck(self):
        wizard = self._run_scan()
        line = wizard.line_ids.filtered(lambda l: l.title_id == self.unused_title)
        wizard.line_ids.filtered(lambda l: l.id != line.id).write({"selected": False})

        # Simulate a title becoming used after scan but before cleanup.
        self.Partner.create({"name": "Late Linked Partner", "title": self.unused_title.id})
        wizard.action_cleanup_selected()

        self.assertTrue(self.unused_title.exists())
        if "active" in self.unused_title._fields:
            self.assertTrue(self.unused_title.active)
        self.assertEqual(line.status, "skipped")
        self.assertGreater(line.linked_records, 0)

    def test_export_csv(self):
        wizard = self._run_scan()
        wizard.action_export_csv()
        self.assertTrue(wizard.csv_file)
        self.assertEqual(wizard.csv_filename, "stale_partner_titles_preview.csv")
        content = base64.b64decode(wizard.csv_file).decode("utf-8")
        self.assertIn("title_name", content.splitlines()[0])
        self.assertIn("Unused Title X", content)
        log = self.Log.search([("action_mode", "=", "export")], limit=1)
        self.assertTrue(log)

    def test_cleanup_requires_scan(self):
        wizard = self.Wizard.create({})
        with self.assertRaises(UserError):
            wizard.action_cleanup_selected()
