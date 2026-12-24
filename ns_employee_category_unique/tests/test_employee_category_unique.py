from psycopg2 import IntegrityError

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestEmployeeCategoryUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["hr.employee.category"].with_context(active_test=False)

    def test_create_unique_name_ok(self):
        cat = self.Category.create({"name": "NinaSofts Unique Tag A"})
        self.assertTrue(cat.id)

    def test_create_duplicate_name_blocked(self):
        self.Category.create({"name": "NinaSofts Dup Tag"})
        # Core 18.0 hr already has SQL unique(name_uniq); exact duplicate may raise
        # IntegrityError at SQL level, while our Python constraint raises UserError.
        # Both outcomes satisfy "duplicate blocked".
        with mute_logger("odoo.sql_db"):
            with self.assertRaises((UserError, IntegrityError)):
                with self.cr.savepoint():
                    self.Category.create({"name": "NinaSofts Dup Tag"})

    def test_create_duplicate_case_insensitive_blocked(self):
        self.Category.create({"name": "NinaSofts Case Tag"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "ninasofts case tag"})

    def test_create_duplicate_trimmed_blocked(self):
        self.Category.create({"name": "NinaSofts Trim Tag"})
        with self.assertRaises(UserError):
            self.Category.create({"name": "  NinaSofts Trim Tag  "})

    def test_write_duplicate_case_trim_blocked(self):
        self.Category.create({"name": "NinaSofts Write A"})
        cat_b = self.Category.create({"name": "NinaSofts Write B"})
        with self.assertRaises(UserError):
            cat_b.write({"name": "  ninasofts write a  "})
