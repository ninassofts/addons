from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleJournalGroupCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_model = cls.env["account.journal.group"]
        cls.log_model = cls.env["ninassofts.stale.journal.group.cleanup.log"]
        cls.wizard_model = cls.env["ninassofts.stale.journal.group.cleanup.wizard"]
        cls.company = cls.env.company
        cls.journal_model = cls.env["account.journal"]

    def _find_journal_group_field(self):
        """Find the Many2one field on account.journal pointing to account.journal.group."""
        for field_name, field in self.journal_model._fields.items():
            if getattr(field, "type", None) == "many2one" and getattr(field, "comodel_name", None) == "account.journal.group":
                if getattr(field, "store", False):
                    return field_name
        return None

    def _create_group(self, name):
        vals = {"name": name}
        if "company_id" in self.group_model._fields:
            vals["company_id"] = self.company.id
        if "sequence" in self.group_model._fields:
            vals["sequence"] = 99
        return self.group_model.create(vals)

    def _create_journal(self, name, group):
        field_name = self._find_journal_group_field()
        if not field_name:
            self.skipTest("No stored Many2one from account.journal to account.journal.group found on this version.")
        vals = {
            "name": name,
            "type": "general",
            "code": (name[:4].upper() + "X")[:8],
            "company_id": self.company.id,
            field_name: group.id,
        }
        # Odoo 18 journals may require code uniqueness / specific fields; keep minimal.
        return self.journal_model.create(vals)

    def test_reference_scan_detects_unused_group(self):
        stale_group = self._create_group("STALE GROUP TEST")
        ref_counts = self.log_model._collect_group_reference_counts([stale_group.id])
        self.assertEqual(ref_counts[stale_group.id]["count"], 0)

    def test_reference_scan_detects_used_group(self):
        used_group = self._create_group("USED GROUP TEST")
        self._create_journal("JUSED", used_group)
        ref_counts = self.log_model._collect_group_reference_counts([used_group.id])
        self.assertGreater(ref_counts[used_group.id]["count"], 0)
        self.assertIn("account.journal", ref_counts[used_group.id]["details"])

    def test_cleanup_archives_or_unlinks_only_stale_group(self):
        stale_group = self._create_group("STALE CLEAN TEST")
        used_group = self._create_group("USED KEEP TEST")
        self._create_journal("JKEEP", used_group)

        summary = self.log_model._cleanup_groups([stale_group.id, used_group.id], dry_run=False)
        self.assertEqual(summary["errors"], 0)
        self.assertEqual(summary["processed"], 2)

        # Used group must remain.
        self.assertTrue(used_group.exists())
        if "active" in used_group._fields:
            self.assertTrue(used_group.active)

        # Stale group must be archived if active exists, else deleted.
        if "active" in stale_group._fields:
            stale_group = self.group_model.with_context(active_test=False).browse(stale_group.id)
            self.assertTrue(stale_group.exists())
            self.assertFalse(stale_group.active)
            self.assertEqual(summary["archived"], 1)
        else:
            self.assertFalse(stale_group.exists())
            self.assertEqual(summary["unlinked"], 1)

        logs = self.log_model.search([("group_id_snapshot", "in", [stale_group.id, used_group.id])])
        self.assertTrue(logs)
        actions = set(logs.mapped("action_taken"))
        self.assertIn("skipped", actions)
        self.assertTrue({"archived", "unlinked"} & actions)

    def test_wizard_scan_excludes_used_group_by_default(self):
        stale_group = self._create_group("STALE WIZ TEST")
        used_group = self._create_group("USED WIZ TEST")
        self._create_journal("JWIZ", used_group)

        wizard = self.wizard_model.create({"include_non_stale": False})
        wizard.action_scan()

        line_group_ids = set(wizard.line_ids.mapped("group_id"))
        self.assertIn(stale_group.id, line_group_ids)
        self.assertNotIn(used_group.id, line_group_ids)

        stale_line = wizard.line_ids.filtered(lambda l: l.group_id == stale_group.id)
        self.assertTrue(stale_line.is_stale)
        self.assertTrue(stale_line.selected)

    def test_wizard_cleanup_selected_is_safe(self):
        stale_group = self._create_group("STALE WIZ CLEAN")
        used_group = self._create_group("USED WIZ KEEP")
        self._create_journal("JWKC", used_group)

        wizard = self.wizard_model.create({"include_non_stale": True})
        wizard.action_scan()
        # Ensure only stale is selected by default; force-select stale only.
        wizard.line_ids.filtered(lambda l: l.group_id == stale_group.id).selected = True
        wizard.line_ids.filtered(lambda l: l.group_id == used_group.id).selected = False
        wizard.action_cleanup_selected()

        self.assertTrue(used_group.exists())
        if "active" in stale_group._fields:
            stale_group = self.group_model.with_context(active_test=False).browse(stale_group.id)
            self.assertTrue(stale_group.exists())
            self.assertFalse(stale_group.active)
        else:
            self.assertFalse(stale_group.exists())
