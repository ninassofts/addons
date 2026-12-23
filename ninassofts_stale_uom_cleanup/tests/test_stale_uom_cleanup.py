from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStaleUomCleanup(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Uom = cls.env["uom.uom"]
        cls.Wizard = cls.env["ninassofts.stale.uom.cleanup.wizard"]
        cls.Log = cls.env["ninassofts.stale.uom.cleanup.log"]

        # Dedicated category/UoMs for tests (defensive field set).
        cls.category = cls.env["uom.category"].create({"name": "NS Test UoM Category"})
        cls.ref_uom = cls.Uom.create(
            {
                "name": "NS Ref Unit",
                "category_id": cls.category.id,
                "uom_type": "reference",
                "ratio": 1.0,
            }
        )
        cls.unused_uom = cls.Uom.create(
            {
                "name": "NS Unused Unit",
                "category_id": cls.category.id,
                "uom_type": "smaller",
                "ratio": 10.0,
            }
        )
        cls.used_uom = cls.Uom.create(
            {
                "name": "NS Used Unit",
                "category_id": cls.category.id,
                "uom_type": "smaller",
                "ratio": 20.0,
            }
        )

    def _new_wizard(self, name_filter="NS "):
        return self.Wizard.create({"name_filter": name_filter})

    def test_preview_finds_unused_uom(self):
        wizard = self._new_wizard(name_filter="NS Unused")
        wizard.action_preview()
        self.assertTrue(wizard.preview_done)
        self.assertIn(self.unused_uom, wizard.line_ids.mapped("uom_id"))
        self.assertNotIn(self.used_uom, wizard.line_ids.mapped("uom_id"))

    def test_preview_excludes_used_uom(self):
        """A UoM reported as referenced must not be proposed for cleanup."""
        wizard = self._new_wizard(name_filter="NS ")

        def fake_count(_self, uom, _ref_fields):
            if uom.id == self.used_uom.id:
                return 1, ["product.template.uom_id: 1"], True
            if uom.id == self.ref_uom.id:
                return 1, ["product.template.uom_id: 1"], True
            return 0, [], True

        with patch.object(type(self.Wizard), "_count_uom_references", new=fake_count):
            wizard.action_preview()

        found_ids = wizard.line_ids.mapped("uom_id").ids
        self.assertIn(self.unused_uom.id, found_ids)
        self.assertNotIn(self.used_uom.id, found_ids)
        self.assertNotIn(self.ref_uom.id, found_ids)

    def test_cleanup_archives_unused_uom(self):
        wizard = self._new_wizard(name_filter="NS Unused")
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.uom_id.id == self.unused_uom.id)
        self.assertTrue(line)
        (wizard.line_ids - line).write({"selected": False})
        line.selected = True

        wizard.action_cleanup()

        unused = self.Uom.with_context(active_test=False).browse(self.unused_uom.id)
        self.assertTrue(unused.exists())
        if "active" in self.Uom._fields:
            self.assertFalse(unused.active)

        log = self.Log.search([("mode", "=", "cleanup")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.total_skipped, 0)
        self.assertGreaterEqual(log.total_cleaned, 1)

    def test_cleanup_skips_when_reference_appears_on_recheck(self):
        """Server-side recheck must block cleanup if a reference is found."""
        wizard = self._new_wizard(name_filter="NS Unused")
        wizard.action_preview()
        line = wizard.line_ids.filtered(lambda l: l.uom_id.id == self.unused_uom.id)
        self.assertTrue(line)
        (wizard.line_ids - line).write({"selected": False})
        line.selected = True

        def fake_count(_self, uom, _ref_fields):
            if uom.id == self.unused_uom.id:
                return 2, ["product.template.uom_id: 2"], True
            return 0, [], True

        with patch.object(type(self.Wizard), "_count_uom_references", new=fake_count):
            wizard.action_cleanup()

        unused = self.Uom.with_context(active_test=False).browse(self.unused_uom.id)
        self.assertTrue(unused.exists())
        if "active" in self.Uom._fields:
            self.assertTrue(unused.active)

        log = self.Log.search([("mode", "=", "cleanup")], limit=1, order="id desc")
        self.assertTrue(log)
        self.assertEqual(log.total_cleaned, 0)
        self.assertGreaterEqual(log.total_skipped, 1)

    def test_cleanup_refuses_without_preview(self):
        wizard = self._new_wizard(name_filter="NS Unused")
        with self.assertRaises(UserError):
            wizard.action_cleanup()
