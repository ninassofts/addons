from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStalePartnerIndustryCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Industry = cls.env["res.partner.industry"].with_context(active_test=False)
        cls.Partner = cls.env["res.partner"]
        cls.Wizard = cls.env["ninassofts.stale.partner.industry.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.partner.industry.cleanup.log"]

        cls.industry_unused = cls.Industry.create({"name": "Unused Industry Test NS"})
        cls.industry_used = cls.Industry.create({"name": "Used Industry Test NS"})
        cls.partner = cls.Partner.create(
            {
                "name": "Partner With Industry NS",
                "industry_id": cls.industry_used.id,
            }
        )

    def _scan_wizard(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_preview_finds_unused_and_excludes_used(self):
        wizard = self._scan_wizard()
        industry_ids = wizard.line_ids.mapped("industry_id").ids
        self.assertIn(self.industry_unused.id, industry_ids)
        self.assertNotIn(self.industry_used.id, industry_ids)

        unused_line = wizard.line_ids.filtered(lambda l: l.industry_id == self.industry_unused)
        self.assertEqual(len(unused_line), 1)
        self.assertEqual(unused_line.linked_count, 0)
        self.assertTrue(unused_line.selected)

    def test_cleanup_archives_unused_industry_and_logs(self):
        wizard = self._scan_wizard()
        unused_line = wizard.line_ids.filtered(lambda l: l.industry_id == self.industry_unused)
        self.assertTrue(unused_line)

        # Ensure only the target is selected to make the assertion precise.
        wizard.line_ids.write({"selected": False})
        unused_line.selected = True

        action = wizard.action_cleanup_selected()
        self.assertEqual(action.get("res_model"), "ninassofts.stale.partner.industry.cleanup.log")

        # Industry should be archived if 'active' exists, otherwise deleted.
        industry = self.Industry.browse(self.industry_unused.id)
        if "active" in self.Industry._fields:
            self.assertTrue(industry.exists())
            self.assertFalse(industry.active)
            expected_action = "archived"
        else:
            self.assertFalse(industry.exists())
            expected_action = "deleted"

        log = self.Log.search(
            [
                ("industry_original_id", "=", self.industry_unused.id),
                ("action", "=", expected_action),
            ],
            limit=1,
        )
        self.assertTrue(log)
        self.assertEqual(log.linked_count, 0)

    def test_cleanup_skips_when_links_exist_server_side_recheck(self):
        wizard = self._scan_wizard()
        # Force a stale line for a used industry to simulate race/stale preview.
        stale_line = self.env["ninassofts.stale.partner.industry.cleanup.wizard.line"].create(
            {
                "wizard_id": wizard.id,
                "industry_id": self.industry_used.id,
                "industry_name": self.industry_used.name,
                "linked_count": 0,
                "recommended_action": "archive" if "active" in self.Industry._fields else "delete",
                "selected": True,
            }
        )
        # Select only the stale line.
        wizard.line_ids.filtered(lambda l: l.id != stale_line.id).write({"selected": False})

        wizard.action_cleanup_selected()

        industry = self.Industry.browse(self.industry_used.id)
        self.assertTrue(industry.exists())
        if "active" in industry._fields:
            self.assertTrue(industry.active)

        log = self.Log.search(
            [
                ("industry_original_id", "=", self.industry_used.id),
                ("action", "=", "skipped"),
            ],
            limit=1,
            order="id desc",
        )
        self.assertTrue(log)
        self.assertGreater(log.linked_count, 0)

    def test_export_csv_returns_download_action(self):
        wizard = self._scan_wizard()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        self.assertIn("download=true", action.get("url", ""))
