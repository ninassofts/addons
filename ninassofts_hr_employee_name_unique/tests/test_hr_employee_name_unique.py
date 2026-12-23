# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrEmployeeNameUnique(TransactionCase):
    """Vérifie la contrainte d'unicité du nom de l'employé."""

    def setUp(self):
        super().setUp()
        self.Employee = self.env["hr.employee"]

    def test_different_names_allowed(self):
        self.Employee.create({"name": "Alice Dupont"})
        self.Employee.create({"name": "Bob Martin"})
        self.assertEqual(len(self.Employee), 2)

    def test_duplicate_case_insensitive_blocked(self):
        self.Employee.create({"name": "Alice Dupont"})
        with self.assertRaises(UserError):
            self.Employee.create({"name": "alice dupont"})

    def test_duplicate_with_spaces_blocked(self):
        self.Employee.create({"name": "Alice Dupont"})
        with self.assertRaises(UserError):
            self.Employee.create({"name": "  Alice  Dupont  "})

    def test_empty_name_ignored(self):
        self.Employee.create({"name": False})
        self.Employee.create({"name": ""})
        self.Employee.create({"name": "   "})
        self.assertEqual(len(self.Employee), 3)

    def test_duplicate_including_archived_blocked(self):
        employee = self.Employee.create({"name": "Carl Lewis"})
        employee.active = False
        with self.assertRaises(UserError):
            self.Employee.create({"name": "CARL LEWIS"})

    def test_write_to_duplicate_blocked(self):
        employee1 = self.Employee.create({"name": "Alice Dupont"})
        employee2 = self.Employee.create({"name": "Bob Martin"})
        with self.assertRaises(UserError):
            employee2.write({"name": "alice dupont"})
