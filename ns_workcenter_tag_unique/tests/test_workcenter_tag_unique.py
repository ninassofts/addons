from psycopg2 import IntegrityError

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestWorkcenterTagUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["mrp.workcenter.tag"]

    def test_unique_name_ok(self):
        tag = self.Tag.create({"name": "Assembly"})
        self.assertTrue(tag.id)
        tag2 = self.Tag.create({"name": "Packaging"})
        self.assertTrue(tag2.id)

    def test_duplicate_name_blocked(self):
        self.Tag.create({"name": "CNC"})
        # Core Odoo 18 has a SQL unique(name) constraint on mrp.workcenter.tag;
        # exact duplicates may be caught by SQL (IntegrityError) or by our Python
        # constraint (UserError). Both block the duplicate as required.
        with self.assertRaises((UserError, IntegrityError)):
            with mute_logger("odoo.sql_db"), self.env.cr.savepoint():
                self.Tag.create({"name": "CNC"})

    def test_case_insensitive_duplicate_blocked(self):
        self.Tag.create({"name": "Welding"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "welding"})

    def test_trimmed_duplicate_blocked(self):
        self.Tag.create({"name": "Painting"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "  Painting  "})

    def test_case_and_trim_duplicate_blocked_on_write(self):
        self.Tag.create({"name": "Cutting"})
        tag = self.Tag.create({"name": "Drilling"})
        with self.assertRaises(UserError):
            tag.write({"name": "  cutting "})
