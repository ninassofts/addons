from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleProductCategoryCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["product.category"].with_context(active_test=False)
        cls.ProductTemplate = cls.env["product.template"]
        cls.Wizard = cls.env["ninassofts.stale.category.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.category.cleanup.log"]

        cls.parent_category = cls.Category.create({"name": "NS Test Parent"})
        cls.child_category = cls.Category.create(
            {"name": "NS Test Child", "parent_id": cls.parent_category.id}
        )
        cls.used_category = cls.Category.create({"name": "NS Test Used"})
        cls.unused_category = cls.Category.create({"name": "NS Test Unused"})
        cls.product = cls.ProductTemplate.create(
            {
                "name": "NS Test Product",
                "categ_id": cls.used_category.id,
                "type": "consu",
            }
        )

    def _run_scan(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        return wizard

    def _line_for_category(self, wizard, category):
        return wizard.line_ids.filtered(lambda l: l.category_id.id == category.id)

    def test_scan_detects_unused_category(self):
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.unused_category)
        self.assertTrue(line, "Unused category should appear in preview lines.")
        self.assertTrue(line.is_stale)
        self.assertTrue(line.selected)
        self.assertEqual(line.reference_count, 0)
        self.assertFalse(line.has_children)

    def test_scan_excludes_used_category(self):
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.used_category)
        self.assertTrue(line)
        self.assertFalse(line.is_stale)
        self.assertFalse(line.selected)
        self.assertGreater(line.reference_count, 0)
        self.assertIn("product.template", line.reference_details)

    def test_scan_excludes_category_with_children(self):
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.parent_category)
        self.assertTrue(line)
        self.assertFalse(line.is_stale)
        self.assertTrue(line.has_children)
        self.assertIn("child_id", line.reference_details)

    def test_cleanup_archives_or_unlinks_unused_category(self):
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.unused_category)
        self.assertTrue(line.is_stale)
        line.selected = True
        # Keep only the target line selected to make the test deterministic.
        (wizard.line_ids - line).write({"selected": False})

        has_active = "active" in self.Category._fields
        wizard.action_cleanup_selected()

        if has_active:
            self.assertTrue(self.unused_category.exists())
            self.assertFalse(self.unused_category.active)
            log = self.Log.search(
                [
                    ("category_id_snapshot", "=", self.unused_category.id),
                    ("action_taken", "=", "archived"),
                ],
                limit=1,
            )
            self.assertTrue(log)
        else:
            self.assertFalse(self.unused_category.exists())
            log = self.Log.search(
                [
                    ("category_id_snapshot", "=", self.unused_category.id),
                    ("action_taken", "=", "unlinked"),
                ],
                limit=1,
            )
            self.assertTrue(log)

    def test_cleanup_rechecks_before_action(self):
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.unused_category)
        self.assertTrue(line.is_stale)
        line.selected = True
        (wizard.line_ids - line).write({"selected": False})

        # Make category used after scan but before cleanup.
        self.ProductTemplate.create(
            {
                "name": "NS Test Product 2",
                "categ_id": self.unused_category.id,
                "type": "consu",
            }
        )

        wizard.action_cleanup_selected()

        self.assertTrue(self.unused_category.exists())
        if "active" in self.Category._fields:
            self.assertTrue(self.unused_category.active)
        log = self.Log.search(
            [
                ("category_id_snapshot", "=", self.unused_category.id),
                ("action_taken", "=", "skipped"),
            ],
            limit=1,
        )
        self.assertTrue(log)
        self.assertIn("linked", (log.reason or "").lower())

    def test_export_csv(self):
        wizard = self._run_scan()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertTrue(wizard.export_file)
        self.assertEqual(wizard.export_filename, "stale_product_categories_preview.csv")

    def test_cleanup_requires_selection(self):
        wizard = self._run_scan()
        wizard.line_ids.write({"selected": False})
        with self.assertRaises(UserError):
            wizard.action_cleanup_selected()

    def test_cron_cleanup_is_safe(self):
        # Ensure only our target is stale by making others used where relevant.
        # The cron cleans all stale categories; limit scope by archiving/deleting
        # only after confirming our category is included.
        wizard = self._run_scan()
        line = self._line_for_category(wizard, self.unused_category)
        self.assertTrue(line.is_stale)

        self.Wizard.action_cron_cleanup()

        has_active = "active" in self.Category._fields
        if has_active:
            self.assertFalse(self.unused_category.active)
        else:
            self.assertFalse(self.unused_category.exists())

        # Used category and parent must remain.
        self.assertTrue(self.used_category.exists())
        self.assertTrue(self.parent_category.exists())
        self.assertTrue(self.child_category.exists())
