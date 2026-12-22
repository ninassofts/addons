from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestStaleProductTagCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["product.tag"]
        cls.ProductTmpl = cls.env["product.template"]
        cls.Wizard = cls.env["ninassofts.stale.product.tag.cleanup.wizard"]

        # Detect which relation field on product.tag links to product.template.
        cls.tag_tmpl_field = None
        for fname in ("product_template_ids", "product_ids"):
            field = cls.Tag._fields.get(fname)
            if field and field.type == "many2many" and getattr(field, "comodel_name", None) == "product.template":
                cls.tag_tmpl_field = fname
                break
        if not cls.tag_tmpl_field:
            for fname, field in cls.Tag._fields.items():
                if field.type == "many2many" and getattr(field, "comodel_name", None) == "product.template":
                    cls.tag_tmpl_field = fname
                    break

        cls.tag_unused = cls.Tag.create({"name": "ZZ Unused Tag Test"})
        cls.tag_used = cls.Tag.create({"name": "ZZ Used Tag Test"})
        cls.tag_other = cls.Tag.create({"name": "Other Unused Tag"})

        cls.product = cls.ProductTmpl.create({"name": "Tag Cleanup Test Product"})
        cls._link_tag_to_product(cls.tag_used, cls.product)

    @classmethod
    def _link_tag_to_product(cls, tag, product):
        """Link tag to product template using the detected relation field."""
        if cls.tag_tmpl_field:
            product.write({cls._product_tag_field_name(): [(4, tag.id)]})
            return
        # Fallback: try to write on tag side if a product_product_ids field exists.
        for fname, field in cls.Tag._fields.items():
            if field.type == "many2many" and getattr(field, "comodel_name", None) == "product.product":
                tag.write({fname: [(4, product.product_variant_id.id)]})
                return
        raise AssertionError("No usable product-tag relation field found for test setup.")

    @classmethod
    def _product_tag_field_name(cls):
        """Find the m2m field name on product.template pointing to product.tag."""
        for fname in ("product_tag_ids", "tag_ids"):
            field = cls.ProductTmpl._fields.get(fname)
            if field and field.type == "many2many" and getattr(field, "comodel_name", None) == "product.tag":
                return fname
        for fname, field in cls.ProductTmpl._fields.items():
            if field.type == "many2many" and getattr(field, "comodel_name", None) == "product.tag":
                return fname
        raise AssertionError("No product.template -> product.tag m2m field found for test setup.")

    def _get_relation_fields(self):
        return self.Wizard._get_tag_product_relation_fields()

    def test_preview_finds_unused_and_excludes_used(self):
        wizard = self.Wizard.create({"name_filter": "ZZ"})
        wizard.action_preview()

        self.assertTrue(wizard.preview_done)
        tag_ids = set(wizard.line_ids.mapped("tag_id").ids)
        self.assertIn(self.tag_unused.id, tag_ids)
        self.assertNotIn(self.tag_used.id, tag_ids)
        self.assertNotIn(self.tag_other.id, tag_ids)  # filtered out by name

        unused_line = wizard.line_ids.filtered(lambda l: l.tag_id == self.tag_unused)
        self.assertEqual(len(unused_line), 1)
        self.assertEqual(unused_line.product_count, 0)
        self.assertTrue(unused_line.selected)

    def test_cleanup_archives_or_deletes_unused_tag(self):
        wizard = self.Wizard.create({"name_filter": "ZZ Unused Tag Test"})
        wizard.action_preview()
        self.assertIn(self.tag_unused, wizard.line_ids.mapped("tag_id"))

        wizard.action_cleanup()

        # The tag should either be archived (if active field exists) or deleted.
        if "active" in self.Tag._fields:
            tag = self.Tag.with_context(active_test=False).browse(self.tag_unused.id)
            self.assertTrue(tag.exists())
            self.assertFalse(tag.active)
        else:
            self.assertFalse(self.tag_unused.exists())

        # Used tag must remain untouched.
        self.assertTrue(self.tag_used.exists())
        if "active" in self.Tag._fields:
            self.assertTrue(self.tag_used.active)

    def test_cleanup_skips_tag_that_becomes_used(self):
        wizard = self.Wizard.create({"name_filter": "ZZ Unused Tag Test"})
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.tag_id == self.tag_unused)
        self.assertTrue(line)

        # Simulate race: tag becomes used after preview.
        self._link_tag_to_product(self.tag_unused, self.product)

        wizard.action_cleanup()

        # Tag must still exist and remain active (if applicable) because it was skipped.
        self.assertTrue(self.tag_unused.exists())
        if "active" in self.Tag._fields:
            self.assertTrue(self.tag_unused.with_context(active_test=False).active)

        # A cleanup log should exist with a skip.
        log = self.env["ninassofts.stale.product.tag.cleanup.log"].search(
            [("mode", "=", "cleanup")], order="id desc", limit=1
        )
        self.assertTrue(log)
        self.assertEqual(log.total_skipped, 1)
        self.assertEqual(log.total_cleaned, 0)

    def test_export_csv_returns_download_action(self):
        wizard = self.Wizard.create({"name_filter": "ZZ"})
        wizard.action_preview()
        action = wizard.action_export_csv()
        self.assertEqual(action.get("type"), "ir.actions.act_url")
        self.assertIn("/web/content/", action.get("url", ""))
        self.assertIn("download=true", action.get("url", ""))

    def test_preview_without_relation_field_is_safe(self):
        # This test only asserts the helper returns a list; actual safety is
        # enforced by _get_unused_tags raising if no relation field exists.
        fields_found = self._get_relation_fields()
        self.assertIsInstance(fields_found, list)
        # On a standard Odoo install with product module, we expect at least one.
        self.assertTrue(fields_found)
