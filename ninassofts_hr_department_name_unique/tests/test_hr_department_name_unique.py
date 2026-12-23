from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrDepartmentNameUnique(TransactionCase):
    """Vérifie la contrainte d'unicité du nom de département RH."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Department = cls.env["hr.department"]

    def _create(self, name):
        return self.Department.create({"name": name})

    def test_two_different_names_allowed(self):
        self._create("Informatique")
        self._create("Ressources Humaines")
        self.assertEqual(self.Department.search_count([]), 2)

    def test_duplicate_exact_case_blocked(self):
        self._create("Informatique")
        with self.assertRaises(UserError):
            self._create("Informatique")

    def test_duplicate_case_insensitive_blocked(self):
        self._create("Informatique")
        with self.assertRaises(UserError):
            self._create("informatique")

    def test_duplicate_with_spaces_blocked(self):
        self._create(" Informatique ")
        with self.assertRaises(UserError):
            self._create("  INFORMATIQUE  ")

    def test_whitespace_only_names_ignored(self):
        self._create(" ")
        self._create("  ")
        self.assertEqual(self.Department.search_count([]), 2)

    def test_archived_department_counts(self):
        department = self._create("Comptabilité")
        department.write({"active": False})
        with self.assertRaises(UserError):
            self._create("COMPTABILITÉ")

    def test_write_to_duplicate_blocked(self):
        d1 = self._create("Comptabilité")
        d2 = self._create("Ventes")
        with self.assertRaises(UserError):
            d2.write({"name": "comptabilité"})

    def test_duplicate_error_message_friendly(self):
        self._create("Logistique")
        with self.assertRaises(UserError) as caught:
            self._create("LOGISTIQUE")
        self.assertIn("déjà utilisé", str(caught.exception))
