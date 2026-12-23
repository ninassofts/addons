from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerTitleUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Use a unique prefix to avoid collisions with existing demo/data titles.
        cls.title = cls.env["res.partner.title"].create({"name": "XNST Unique Title"})

    def test_unique_title_name_allowed(self):
        other = self.env["res.partner.title"].create({"name": "XNST Another Title"})
        self.assertTrue(other.id)

    def test_duplicate_title_name_blocked(self):
        with self.assertRaises(UserError):
            self.env["res.partner.title"].create({"name": "XNST Unique Title"})

    def test_duplicate_title_name_case_insensitive_blocked(self):
        with self.assertRaises(UserError):
            self.env["res.partner.title"].create({"name": "xnst unique title"})

    def test_duplicate_title_name_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.env["res.partner.title"].create({"name": "  XNST Unique Title  "})

    def test_duplicate_on_write_blocked(self):
        other = self.env["res.partner.title"].create({"name": "XNST Write Target"})
        with self.assertRaises(UserError):
            other.write({"name": "  xnst UNIQUE title  "})

    def test_empty_name_ignored_by_constraint(self):
        # The constraint must ignore empty names; required-field enforcement is
        # handled by the base field definition / ORM, not by this module.
        # This ensures the constraint itself does not crash on falsy values.
        record = self.env["res.partner.title"].new({"name": False})
        # Should not raise UserError.
        record._check_unique_title_name()
