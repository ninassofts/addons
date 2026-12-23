from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestStaleAccountTaxGroupCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.TaxGroup = cls.env["account.tax.group"].with_context(active_test=False)
        cls.Tax = cls.env["account.tax"]
        cls.Wizard = cls.env["ninassofts.stale.account.tax.group.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.account.tax.group.cleanup.log"]

        cls.group_unused = cls.TaxGroup.create(
            {
                "name": "NS Unused Tax Group",
                "sequence": 999,
                **({"company_id": cls.company.id} if "company_id" in cls.TaxGroup._fields else {}),
            }
        )
        cls.group_used = cls.TaxGroup.create(
            {
                "name": "NS Used Tax Group",
                "sequence": 998,
                **({"company_id": cls.company.id} if "company_id" in cls.TaxGroup._fields else {}),
            }
        )

        tax_vals = {
            "name": "NS Test Tax 15%",
            "amount_type": "percent",
            "amount": 15.0,
            "type_tax_use": "sale",
            "company_id": cls.company.id,
            "tax_group_id": cls.group_used.id,
        }
        # Defensive: only set fields that exist.
        tax_vals = {k: v for k, v in tax_vals.items() if k in cls.Tax._fields}
        cls.tax = cls.Tax.create(tax_vals)

    def _run_scan(self):
        wizard = self.Wizard.create({"company_id": self.company.id})
        wizard.action_scan()
        return wizard

    def _line_for_group(self, wizard, group):
        return wizard.line_ids.filtered(lambda l: l.tax_group_id.id == group.id)

    def test_preview_finds_unused_group(self):
        wizard = self._run_scan()
        line = self._line_for_group(wizard, self.group_unused)
        self.assertTrue(line, "Unused tax group should appear in scan results.")
        self.assertEqual(line.status, "candidate")
        self.assertEqual(line.reference_count, 0)
        self.assertTrue(line.selected)

    def test_preview_excludes_used_group(self):
        wizard = self._run_scan()
        line = self._line_for_group(wizard, self.group_used)
        self.assertTrue(line, "Used tax group should appear in scan results.")
        self.assertEqual(line.status, "has_references")
        self.assertGreater(line.reference_count, 0)
        self.assertFalse(line.selected)
        self.assertIn("account.tax.tax_group_id", line.reference_details)

    def test_cleanup_archives_or_deletes_unused_group(self):
        wizard = self._run_scan()
        line = self._line_for_group(wizard, self.group_unused)
        self.assertEqual(line.status, "candidate")

        # Clean only the unused group line.
        wizard.line_ids.filtered(lambda l: l.tax_group_id != self.group_unused).write({"selected": False})
        line.write({"selected": True})
        wizard.action_clean_selected()

        # The group should be archived if active exists, else deleted.
        if "active" in self.group_unused._fields:
            self.assertTrue(self.group_unused.exists())
            self.assertFalse(self.group_unused.active)
            self.assertEqual(line.status, "cleaned")
        else:
            self.assertFalse(self.group_unused.exists())
            self.assertEqual(line.status, "cleaned")

        log = self.Log.search(
            [
                ("tax_group_name", "=", self.group_unused.display_name),
                ("action", "in", ["archived", "deleted"]),
            ],
            limit=1,
        )
        self.assertTrue(log, "A cleanup log should be created for the cleaned group.")

    def test_cleanup_skips_when_reference_appears_after_scan(self):
        # Create a fresh unused group, scan, then attach a tax before cleanup.
        group = self.TaxGroup.create(
            {
                "name": "NS Late Used Tax Group",
                "sequence": 997,
                **({"company_id": self.company.id} if "company_id" in self.TaxGroup._fields else {}),
            }
        )
        wizard = self._run_scan()
        line = self._line_for_group(wizard, group)
        self.assertEqual(line.status, "candidate")
        self.assertTrue(line.selected)

        tax_vals = {
            "name": "NS Late Tax 5%",
            "amount_type": "percent",
            "amount": 5.0,
            "type_tax_use": "purchase",
            "company_id": self.company.id,
            "tax_group_id": group.id,
        }
        tax_vals = {k: v for k, v in tax_vals.items() if k in self.Tax._fields}
        self.Tax.create(tax_vals)

        wizard.line_ids.filtered(lambda l: l.id != line.id).write({"selected": False})
        wizard.action_clean_selected()

        self.assertTrue(group.exists())
        if "active" in group._fields:
            self.assertTrue(group.active)
        self.assertEqual(line.status, "has_references")

        skip_log = self.Log.search(
            [
                ("tax_group_id", "=", group.id),
                ("action", "=", "skipped"),
            ],
            limit=1,
        )
        self.assertTrue(skip_log, "A skip log should be created when server-side recheck finds references.")

    def test_export_csv_requires_scan(self):
        wizard = self.Wizard.create({"company_id": self.company.id})
        with self.assertRaises(UserError):
            wizard.action_export_csv()
