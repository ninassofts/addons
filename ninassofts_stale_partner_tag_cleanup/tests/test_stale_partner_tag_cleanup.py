from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStalePartnerTagCleanup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["res.partner.category"].with_context(active_test=False)
        cls.Partner = cls.env["res.partner"]
        cls.Wizard = cls.env["ninassofts.stale.partner.tag.cleanup.wizard"]

    def test_preview_finds_unused_tag(self):
        tag = self.Category.create({"name": "Unused Tag Test"})
        wizard = self.Wizard.create({})
        self.assertTrue(wizard.line_ids)
        self.assertIn(tag, wizard.line_ids.mapped("category_id"))

    def test_preview_excludes_used_tag(self):
        tag = self.Category.create({"name": "Used Tag Test"})
        self.Partner.create({"name": "Partner With Tag", "category_id": [(6, 0, [tag.id])]})
        wizard = self.Wizard.create({})
        self.assertNotIn(tag, wizard.line_ids.mapped("category_id"))

    def test_cleanup_unused_tag(self):
        tag = self.Category.create({"name": "Cleanup Tag Test"})
        wizard = self.Wizard.create({})
        line = wizard.line_ids.filtered(lambda l: l.category_id == tag)
        self.assertTrue(line)
        line.selected = True
        (wizard.line_ids - line).write({"selected": False})
        wizard.action_cleanup_selected()
        tag = self.Category.browse(tag.id).exists()
        if tag:
            if "active" in tag._fields:
                self.assertFalse(tag.active)
            else:
                self.fail("Unused tag should have been deleted when no active field exists")
        log = self.env["ninassofts.stale.partner.tag.cleanup.log"].search([("tag_id_original", "=", line.category_id.id)], limit=1)
        self.assertTrue(log)
