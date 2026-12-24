from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools.misc import mute_logger


@tagged("post_install", "-at_install")
class TestUtmTagUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["utm.tag"].with_context(active_test=False)

    def test_unique_tag_name_ok(self):
        tag = self.Tag.create({"name": "Newsletter 2026"})
        self.assertTrue(tag.id)
        other = self.Tag.create({"name": "Newsletter 2027"})
        self.assertTrue(other.id)

    def test_duplicate_tag_name_blocked(self):
        self.Tag.create({"name": "Spring Campaign"})
        # Core utm.tag has a SQL unique(name) in Odoo 18; depending on flush
        # order this may surface as UserError (our constraint) or as a DB
        # IntegrityError/ValidationError. The key business rule is: it is blocked.
        with self.assertRaises(Exception) as ctx:
            with mute_logger("odoo.sql_db"):
                self.Tag.create({"name": "Spring Campaign"})
        self.assertIsInstance(
            ctx.exception,
            (UserError, ValidationError, IntegrityError),
        )

    def test_duplicate_tag_name_case_insensitive_blocked(self):
        self.Tag.create({"name": "Summer Sale"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "summer sale"})

    def test_duplicate_tag_name_trim_blocked(self):
        self.Tag.create({"name": "Autumn"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "  Autumn  "})

    def test_duplicate_tag_name_case_and_trim_blocked_on_write(self):
        self.Tag.create({"name": "Black Friday"})
        tag = self.Tag.create({"name": "Cyber Monday"})
        with self.assertRaises(UserError):
            tag.write({"name": "  black friday  "})

    def test_empty_name_ignored_by_python_constraint(self):
        # Core field is required=True; this test ensures our constraint does not
        # crash on falsy names if encountered defensively.
        # We call the constraint method directly on a record with empty name.
        tag = self.Tag.new({"name": False})
        # Should not raise
        tag._check_unique_tag_name()
