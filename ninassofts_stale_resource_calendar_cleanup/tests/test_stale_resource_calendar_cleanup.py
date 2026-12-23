from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleResourceCalendarCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Calendar = cls.env["resource.calendar"]
        cls.Resource = cls.env["resource.resource"]
        cls.Wizard = cls.env["ninassofts.stale.resource.calendar.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.resource.calendar.cleanup.log"]

        cls.unused_calendar = cls.Calendar.create({"name": "Unused Calendar Test"})
        cls.used_calendar = cls.Calendar.create({"name": "Used Calendar Test"})
        cls.resource = cls.Resource.create(
            {
                "name": "Test Resource",
                "calendar_id": cls.used_calendar.id,
            }
        )

    def test_scan_finds_unused_and_excludes_used(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        self.assertTrue(wizard.scanned)
        self.assertIn(self.unused_calendar, wizard.line_ids.mapped("calendar_id"))
        self.assertNotIn(self.used_calendar, wizard.line_ids.mapped("calendar_id"))

        unused_line = wizard.line_ids.filtered(lambda l: l.calendar_id == self.unused_calendar)
        self.assertEqual(unused_line.reference_count, 0)
        self.assertTrue(unused_line.selected)

    def test_cleanup_archives_unused_calendar(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        unused_line = wizard.line_ids.filtered(lambda l: l.calendar_id == self.unused_calendar)
        wizard.line_ids.filtered(lambda l: l.calendar_id != self.unused_calendar).write({"selected": False})
        self.assertTrue(unused_line)

        wizard.action_cleanup()

        # Calendar should be archived if active exists, otherwise deleted.
        if "active" in self.unused_calendar._fields:
            self.assertFalse(self.unused_calendar.active)
            action = "archive"
        else:
            self.assertFalse(self.unused_calendar.exists())
            action = "unlink"

        log = self.Log.search(
            [
                ("calendar_name", "=", "Unused Calendar Test"),
                ("action_taken", "=", action),
            ],
            limit=1,
        )
        self.assertTrue(log)

    def test_cleanup_skips_calendar_when_reference_appears(self):
        # Make calendar look stale first, then attach resource before cleanup.
        temp_calendar = self.Calendar.create({"name": "Temp Calendar Test"})
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = wizard.line_ids.filtered(lambda l: l.calendar_id == temp_calendar)
        self.assertTrue(line)
        wizard.line_ids.filtered(lambda l: l.calendar_id != temp_calendar).write({"selected": False})

        self.Resource.create({"name": "Late Resource", "calendar_id": temp_calendar.id})
        wizard.action_cleanup()

        # Server-side recheck must prevent cleanup.
        if "active" in temp_calendar._fields:
            self.assertTrue(temp_calendar.active)
        self.assertTrue(temp_calendar.exists())

        skip_log = self.Log.search(
            [
                ("calendar_name", "=", "Temp Calendar Test"),
                ("action_taken", "=", "skip"),
            ],
            limit=1,
        )
        self.assertTrue(skip_log)

    def test_export_csv(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertTrue(wizard.export_file)
        self.assertTrue(wizard.export_filename.endswith(".csv"))
