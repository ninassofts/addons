from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleCountryGroupCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.CountryGroup = cls.env["res.country.group"]
        cls.Log = cls.env["ninassofts.stale.country.group.cleanup.log"]
        cls.Wizard = cls.env["ninassofts.stale.country.group.cleanup.wizard"]
        cls.country = cls.env.ref("base.us")

    def _create_wizard_with_scan(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_preview_finds_unused_and_excludes_used_group(self):
        used_group = self.CountryGroup.create({"name": "Test Used Group NS"})
        unused_group = self.CountryGroup.create({"name": "Test Unused Group NS"})
        # Link used_group to a country (M2M on res.country.country_group_ids).
        self.country.write({"country_group_ids": [(4, used_group.id)]})

        wizard = self._create_wizard_with_scan()
        stale_ids = wizard.line_ids.mapped("country_group_id").ids

        self.assertIn(unused_group.id, stale_ids)
        self.assertNotIn(used_group.id, stale_ids)

    def test_cleanup_safe_archives_or_unlinks_unused_group(self):
        group = self.CountryGroup.create({"name": "Test Cleanup Group NS"})
        wizard = self._create_wizard_with_scan()
        line = wizard.line_ids.filtered(lambda l: l.country_group_id.id == group.id)
        self.assertTrue(line)
        line.selected = True
        # Ensure only this line is selected to keep the test focused.
        (wizard.line_ids - line).write({"selected": False})

        wizard.action_cleanup_selected()

        log = self.Log.search(
            [("country_group_id_res", "=", group.id)], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertEqual(log.status, "done")
        self.assertIn(log.action_taken, ("archive", "unlink"))

        if "active" in group._fields:
            self.assertFalse(group.exists().active)
        else:
            self.assertFalse(group.exists())

    def test_cleanup_skips_group_when_link_appears(self):
        group = self.CountryGroup.create({"name": "Test Skip Group NS"})
        wizard = self._create_wizard_with_scan()
        line = wizard.line_ids.filtered(lambda l: l.country_group_id.id == group.id)
        self.assertTrue(line)

        # Simulate a link appearing after preview but before cleanup.
        self.country.write({"country_group_ids": [(4, group.id)]})
        line.selected = True
        (wizard.line_ids - line).write({"selected": False})

        wizard.action_cleanup_selected()

        log = self.Log.search(
            [("country_group_id_res", "=", group.id)], limit=1, order="id desc"
        )
        self.assertTrue(log)
        self.assertEqual(log.status, "skipped")
        self.assertEqual(log.action_taken, "none")
        self.assertTrue(group.exists())

    def test_export_csv_returns_download_action(self):
        self.CountryGroup.create({"name": "Test Export Group NS"})
        wizard = self._create_wizard_with_scan()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertTrue(wizard.export_file)
        self.assertEqual(wizard.export_filename, "stale_country_groups_preview.csv")
