import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleUomCategoryCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.UomCategory = cls.env["uom.category"]
        cls.Uom = cls.env["uom.uom"]
        cls.Wizard = cls.env["ninassofts.stale.uom.category.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.uom.category.cleanup.log"]

        cls.admin_user = cls.env.ref("base.user_admin")
        cls.basic_user = cls.env["res.users"].create({
            "name": "Stale UoM Basic User",
            "login": "stale_uom_basic_user",
            "email": "stale_uom_basic_user@example.com",
            "groups_id": [(6, 0, [cls.env.ref("base.group_user").id])],
        })

    def _create_unused_category(self, name="Unused Test Category"):
        return self.UomCategory.create({"name": name})

    def _create_used_category(self, name="Used Test Category"):
        category = self.UomCategory.create({"name": name})
        # Create a reference UoM in that category so it is clearly used.
        self.Uom.create({
            "name": f"{name} Unit",
            "category_id": category.id,
            "uom_type": "reference",
            "factor": 1.0,
            "rounding": 0.01,
        })
        return category

    def _scan(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def test_preview_finds_unused_category(self):
        unused = self._create_unused_category("Unused Preview Category")
        wizard = self._scan()
        line = wizard.line_ids.filtered(lambda l: l.category_id == unused)
        self.assertTrue(line, "Unused category should appear in preview lines")
        self.assertTrue(line.is_stale, "Unused category should be marked stale")
        self.assertTrue(line.selected, "Stale category should be selected by default")

    def test_preview_excludes_used_category(self):
        used = self._create_used_category("Used Preview Category")
        wizard = self._scan()
        line = wizard.line_ids.filtered(lambda l: l.category_id == used)
        self.assertTrue(line, "Used category should appear in preview")
        self.assertFalse(line.is_stale, "Used category must not be marked stale")
        self.assertFalse(line.selected, "Used category must not be selected")
        self.assertGreater(line.reference_count, 0, "Used category should have references")

    def test_cleanup_safe_for_unused_category(self):
        unused = self._create_unused_category("Unused Cleanup Category")
        wizard = self._scan()
        line = wizard.line_ids.filtered(lambda l: l.category_id == unused)
        self.assertTrue(line.is_stale)
        wizard.action_cleanup_selected()

        if "active" in unused._fields:
            unused = self.UomCategory.with_context(active_test=False).browse(unused.id)
            self.assertTrue(unused.exists(), "Category with active field should still exist")
            self.assertFalse(unused.active, "Unused category should be archived")
        else:
            self.assertFalse(unused.exists(), "Unused category without active field should be deleted")

        log = self.Log.search([("category_name", "=", "Unused Cleanup Category")], limit=1, order="id desc")
        self.assertTrue(log, "Cleanup should create a log entry")
        self.assertIn(log.action_taken, ("archived", "deleted"))

    def test_cleanup_blocks_used_category_server_side_recheck(self):
        used = self._create_used_category("Used Cleanup Category")
        wizard = self._scan()
        line = wizard.line_ids.filtered(lambda l: l.category_id == used)
        # Force-select to simulate stale/wrong selection; server-side recheck must block.
        line.write({"selected": True, "is_stale": True})
        wizard.action_cleanup_selected()

        used = self.UomCategory.browse(used.id)
        self.assertTrue(used.exists(), "Used category must not be deleted")
        if "active" in used._fields:
            self.assertTrue(used.active, "Used category must not be archived")

        log = self.Log.search([("category_name", "=", "Used Cleanup Category")], limit=1, order="id desc")
        self.assertTrue(log, "Blocked cleanup should be logged")
        self.assertEqual(log.action_taken, "skipped")

    def test_export_csv(self):
        self._create_unused_category("CSV Category")
        wizard = self._scan()
        wizard.action_export_csv()
        self.assertTrue(wizard.export_file, "CSV export should produce a file")
        self.assertEqual(wizard.export_filename, "stale_uom_categories_preview.csv")
        content = base64.b64decode(wizard.export_file).decode("utf-8")
        self.assertIn("Category Name", content)
        self.assertIn("CSV Category", content)

    def test_non_admin_cannot_scan(self):
        wizard = self.Wizard.with_user(self.basic_user).create({})
        with self.assertRaises(AccessError):
            wizard.action_scan()

    def test_scan_requires_before_cleanup(self):
        wizard = self.Wizard.create({})
        with self.assertRaises(UserError):
            wizard.action_cleanup_selected()
