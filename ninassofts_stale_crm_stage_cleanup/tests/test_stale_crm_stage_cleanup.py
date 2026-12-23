from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleCrmStageCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Stage = cls.env["crm.stage"].with_context(active_test=False)
        cls.Lead = cls.env["crm.lead"]
        cls.Wizard = cls.env["ninassofts.stale.crm.stage.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.crm.stage.cleanup.log"]

    def _create_stage(self, name, **vals):
        vals.setdefault("name", name)
        return self.Stage.create(vals)

    def _create_lead(self, name, stage, **vals):
        vals.setdefault("name", name)
        vals.setdefault("stage_id", stage.id)
        return self.Lead.create(vals)

    def test_preview_finds_unused_stage_and_excludes_used(self):
        unused = self._create_stage("UNUSED TEST STAGE 37")
        used = self._create_stage("USED TEST STAGE 37")
        self._create_lead("Lead for used stage 37", used)

        wizard = self.Wizard.create({})
        wizard.action_scan()

        stage_ids = wizard.line_ids.mapped("stage_id").ids
        self.assertIn(unused.id, stage_ids)
        self.assertNotIn(used.id, stage_ids)

        line = wizard.line_ids.filtered(lambda l: l.stage_id.id == unused.id)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.linked_count, 0)
        self.assertTrue(line.selected)

    def test_cleanup_archives_unused_stage_when_active_exists(self):
        unused = self._create_stage("ARCHIVE ME STAGE 37")
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line = wizard.line_ids.filtered(lambda l: l.stage_id.id == unused.id)
        self.assertTrue(line)

        wizard.action_cleanup_selected()

        unused = self.Stage.browse(unused.id)
        self.assertTrue(unused.exists())
        if "active" in unused._fields:
            self.assertFalse(unused.active)
            log = self.Log.search(
                [("stage_id_snapshot", "=", unused.id)],
                limit=1,
                order="id desc",
            )
            self.assertEqual(log.action, "archived")
        else:
            # Defensive fallback: if no active field exists, the stage may be deleted.
            self.assertFalse(unused.exists())

    def test_cleanup_skips_stage_when_linked_on_recheck(self):
        stage = self._create_stage("RECHECK STAGE 37")
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line = wizard.line_ids.filtered(lambda l: l.stage_id.id == stage.id)
        self.assertTrue(line)

        # Link a lead after scan to simulate a stale preview/race condition.
        self._create_lead("Late lead 37", stage)

        wizard.action_cleanup_selected()

        stage = self.Stage.browse(stage.id)
        self.assertTrue(stage.exists())
        if "active" in stage._fields:
            self.assertTrue(stage.active)

        log = self.Log.search(
            [("stage_id_snapshot", "=", stage.id)],
            limit=1,
            order="id desc",
        )
        self.assertEqual(log.action, "skipped")
        self.assertIn("recheck", (log.details or "").lower())

    def test_export_csv_generates_file(self):
        self._create_stage("EXPORT STAGE 37")
        wizard = self.Wizard.create({})
        wizard.action_scan()
        wizard.action_export_csv()

        self.assertTrue(wizard.export_file)
        self.assertEqual(wizard.export_filename, "stale_crm_stages_preview.csv")

    def test_cleanup_without_selection_raises(self):
        wizard = self.Wizard.create({})
        with self.assertRaises(UserError):
            wizard.action_cleanup_selected()
