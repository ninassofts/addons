from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleBankCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Bank = cls.env["res.bank"].with_context(active_test=False)
        cls.Partner = cls.env["res.partner"]
        cls.PartnerBank = cls.env["res.partner.bank"]
        cls.Wizard = cls.env["ninassofts.stale.bank.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.bank.cleanup.log"]

        cls.stale_bank = cls.Bank.create({
            "name": "STALE BANK TEST",
            "bic": "STALTEST",
        })
        cls.used_bank = cls.Bank.create({
            "name": "USED BANK TEST",
            "bic": "USEDTEST",
        })
        cls.partner = cls.Partner.create({"name": "Bank Cleanup Test Partner"})
        cls.partner_bank = cls.PartnerBank.create({
            "acc_number": "BE68539007547034",
            "partner_id": cls.partner.id,
            "bank_id": cls.used_bank.id,
        })

    def _get_line(self, wizard, bank):
        return wizard.line_ids.filtered(lambda l: l.bank_id.id == bank.id)

    def test_scan_detects_stale_and_used_banks(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        stale_line = self._get_line(wizard, self.stale_bank)
        used_line = self._get_line(wizard, self.used_bank)

        self.assertTrue(stale_line, "Stale bank should appear in scan results.")
        self.assertTrue(stale_line.is_stale)
        self.assertEqual(stale_line.linked_count, 0)
        self.assertTrue(stale_line.selected)

        self.assertTrue(used_line, "Used bank should appear in scan results.")
        self.assertFalse(used_line.is_stale)
        self.assertGreater(used_line.linked_count, 0)
        self.assertFalse(used_line.selected)
        self.assertIn("res.partner.bank.bank_id", used_line.link_details)

    def test_cleanup_archives_or_deletes_only_stale_bank(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        stale_line = self._get_line(wizard, self.stale_bank)
        used_line = self._get_line(wizard, self.used_bank)
        self.assertTrue(stale_line.is_stale)
        self.assertFalse(used_line.is_stale)

        # Ensure only stale bank is selected.
        stale_line.selected = True
        used_line.selected = False
        wizard.action_cleanup_selected()

        used_bank = self.Bank.browse(self.used_bank.id)
        self.assertTrue(used_bank.exists(), "Used bank must not be removed.")
        if "active" in used_bank._fields:
            self.assertTrue(used_bank.active)

        stale_bank = self.Bank.browse(self.stale_bank.id)
        if "active" in self.Bank._fields:
            self.assertTrue(stale_bank.exists(), "Stale bank should be archived, not deleted.")
            self.assertFalse(stale_bank.active)
            expected_action = "archived"
        else:
            self.assertFalse(stale_bank.exists(), "Stale bank should be deleted when no active field exists.")
            expected_action = "deleted"

        log = self.Log.search([
            ("bank_name", "=", "STALE BANK TEST"),
            ("action_taken", "=", expected_action),
        ], limit=1)
        self.assertTrue(log, "Cleanup should create an audit log entry.")

    def test_cleanup_rechecks_server_side(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        used_line = self._get_line(wizard, self.used_bank)
        # Force-select a used bank to simulate stale/unsafe selection.
        used_line.selected = True
        used_line.is_stale = True
        used_line.linked_count = 0
        used_line.link_details = ""

        wizard.action_cleanup_selected()

        used_bank = self.Bank.browse(self.used_bank.id)
        self.assertTrue(used_bank.exists(), "Used bank must remain when links exist.")
        if "active" in used_bank._fields:
            self.assertTrue(used_bank.active)

        skipped = self.Log.search([
            ("bank_name", "=", "USED BANK TEST"),
            ("action_taken", "=", "skipped"),
        ], limit=1)
        self.assertTrue(skipped, "Server-side recheck should skip linked bank.")
        self.assertGreater(skipped.linked_count, 0)

    def test_export_csv(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        wizard.action_export_csv()
        self.assertTrue(wizard.csv_file)
        self.assertTrue(wizard.csv_filename)
        self.assertIn("stale_bank_cleanup_", wizard.csv_filename)
