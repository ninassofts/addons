from psycopg2 import IntegrityError

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestRecruitmentDegreeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Degree = cls.env["hr.recruitment.degree"].with_context(active_test=False)

    def _create_degree(self, name, **vals):
        vals.setdefault("name", name)
        return self.Degree.create(vals)

    def test_create_unique_degree_ok(self):
        degree = self._create_degree("Master Test Unique")
        self.assertTrue(degree.id)
        self.assertEqual(degree.name, "Master Test Unique")

    def test_duplicate_exact_blocked(self):
        self._create_degree("Bachelor Test Exact")
        # Odoo 18.0 core already defines a SQL unique(name) constraint on
        # hr.recruitment.degree. Exact duplicates may therefore be blocked by the
        # DB constraint (IntegrityError) or by this module's Python constraint
        # (UserError), depending on flush order. Both outcomes block the duplicate.
        with mute_logger("odoo.sql_db"):
            with self.assertRaises((UserError, IntegrityError)):
                with self.env.cr.savepoint():
                    self._create_degree("Bachelor Test Exact")

    def test_duplicate_case_insensitive_blocked(self):
        self._create_degree("License Test Case")
        with self.assertRaises(UserError):
            self._create_degree("license test case")

    def test_duplicate_trimmed_blocked(self):
        self._create_degree("Doctorate Test Trim")
        with self.assertRaises(UserError):
            self._create_degree("  Doctorate Test Trim  ")

    def test_duplicate_case_and_trim_blocked_on_write(self):
        self._create_degree("PhD Test Write")
        degree = self._create_degree("MBA Test Write")
        with self.assertRaises(UserError):
            degree.write({"name": "  phd test write  "})
