import base64

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleProductAttributeCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.attr_model = cls.env["product.attribute"].with_context(active_test=False)
        cls.line_model = cls.env["product.template.attribute.line"]
        cls.wizard_model = cls.env["ninassofts.stale.product.attribute.cleanup.wizard"]
        cls.log_model = cls.env["ninassofts.stale.product.attribute.cleanup.log"]

        cls.unused_attr = cls.attr_model.create({"name": "NS Unused Attribute"})
        cls.used_attr = cls.attr_model.create(
            {
                "name": "NS Used Attribute",
                "value_ids": [
                    (0, 0, {"name": "S"}),
                    (0, 0, {"name": "M"}),
                ],
            }
        )
        cls.template = cls.env["product.template"].create({"name": "NS Test Template"})
        cls.line_model.create(
            {
                "product_tmpl_id": cls.template.id,
                "attribute_id": cls.used_attr.id,
                "value_ids": [(6, 0, cls.used_attr.value_ids.ids)],
            }
        )

    def _run_scan(self):
        wizard = self.wizard_model.create({})
        wizard.action_scan()
        return wizard

    def test_preview_finds_unused_and_excludes_used(self):
        wizard = self._run_scan()
        attr_ids = wizard.line_ids.mapped("attribute_id").ids
        self.assertIn(self.unused_attr.id, attr_ids)
        self.assertNotIn(self.used_attr.id, attr_ids)

        unused_line = wizard.line_ids.filtered(lambda l: l.attribute_id == self.unused_attr)
        self.assertEqual(len(unused_line), 1)
        self.assertTrue(unused_line.selected)
        self.assertEqual(unused_line.template_line_count, 0)

    def test_cleanup_archives_unused_attribute(self):
        wizard = self._run_scan()
        unused_line = wizard.line_ids.filtered(lambda l: l.attribute_id == self.unused_attr)
        self.assertTrue(unused_line)
        # Keep test focused on our attribute.
        wizard.line_ids.filtered(lambda l: l.attribute_id != self.unused_attr).write({"selected": False})

        wizard.action_cleanup_selected()

        self.unused_attr.invalidate_recordset()
        # On Odoo 18 product.attribute has active; archive is the safe default.
        if "active" in self.unused_attr._fields:
            self.assertFalse(self.unused_attr.active)
            action = "archived"
        else:
            self.assertFalse(self.unused_attr.exists())
            action = "deleted"

        log = self.log_model.search(
            [
                ("attribute_id_original", "=", self.unused_attr.id),
                ("action_taken", "=", action),
            ],
            limit=1,
        )
        self.assertTrue(log)
        self.assertEqual(log.attribute_name, "NS Unused Attribute")

    def test_cleanup_skips_when_reference_appears(self):
        wizard = self._run_scan()
        unused_line = wizard.line_ids.filtered(lambda l: l.attribute_id == self.unused_attr)
        self.assertTrue(unused_line)
        wizard.line_ids.filtered(lambda l: l.attribute_id != self.unused_attr).write({"selected": False})

        # Create a template line after scan to force server-side recheck skip.
        attr_value = self.env["product.attribute.value"].create(
            {"name": "NS Val", "attribute_id": self.unused_attr.id}
        )
        self.line_model.create(
            {
                "product_tmpl_id": self.template.id,
                "attribute_id": self.unused_attr.id,
                "value_ids": [(6, 0, attr_value.ids)],
            }
        )

        wizard.action_cleanup_selected()

        self.unused_attr.invalidate_recordset()
        self.assertTrue(self.unused_attr.exists())
        if "active" in self.unused_attr._fields:
            self.assertTrue(self.unused_attr.active)

        log = self.log_model.search(
            [
                ("attribute_id_original", "=", self.unused_attr.id),
                ("action_taken", "=", "skipped"),
            ],
            limit=1,
        )
        self.assertTrue(log)
        self.assertIn("recheck", (log.details or "").lower())

    def test_export_csv(self):
        wizard = self._run_scan()
        wizard.action_export_csv()
        self.assertTrue(wizard.csv_file)
        self.assertEqual(wizard.csv_filename, "stale_product_attribute_cleanup_preview.csv")
        content = base64.b64decode(wizard.csv_file).decode("utf-8")
        self.assertIn("Attribute ID", content)
        self.assertIn("NS Unused Attribute", content)

    def test_unused_attribute_with_owned_values_is_archived(self):
        attr_with_values = self.attr_model.create(
            {
                "name": "NS Unused With Values",
                "value_ids": [(0, 0, {"name": "Red"}), (0, 0, {"name": "Blue"})],
            }
        )
        wizard = self._run_scan()
        line = wizard.line_ids.filtered(lambda l: l.attribute_id == attr_with_values)
        self.assertTrue(line, "Attribute with only owned values and no template lines should be candidate")
        wizard.line_ids.filtered(lambda l: l.attribute_id != attr_with_values).write({"selected": False})
        wizard.action_cleanup_selected()

        attr_with_values.invalidate_recordset()
        if "active" in attr_with_values._fields:
            self.assertFalse(attr_with_values.active)
        log = self.log_model.search(
            [
                ("attribute_id_original", "=", attr_with_values.id),
                ("action_taken", "in", ["archived", "deleted"]),
            ],
            limit=1,
        )
        self.assertTrue(log)

    def test_admin_only_access(self):
        user = self.env["res.users"].create(
            {
                "name": "NS Basic User",
                "login": "ns_basic_user_attr_cleanup",
                "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        # ACL should prevent non-admin from creating/using the wizard.
        with self.assertRaises(AccessError):
            self.wizard_model.with_user(user).create({})
