# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase
from odoo.tests import tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestStockLocationNameUnique(TransactionCase):
    """Tests de la contrainte d'unicité du nom des emplacements de stock."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Location = cls.env["stock.location"]

    def test_create_unique_name_ok(self):
        loc = self.Location.create({"name": "Réception"})
        self.assertEqual(loc.name, "Réception")

    def test_create_duplicate_exact_blocked(self):
        self.Location.create({"name": "Stock"})
        with self.assertRaises(UserError):
            self.Location.create({"name": "Stock"})

    def test_create_duplicate_case_insensitive_blocked(self):
        self.Location.create({"name": "Stock"})
        with self.assertRaises(UserError):
            self.Location.create({"name": "  STOCK  "})

    def test_create_whitespace_name_ignored(self):
        loc = self.Location.create({"name": "   "})
        self.assertEqual(loc.name, "   ")

    def test_create_duplicate_across_archived_blocked(self):
        loc = self.Location.create({"name": "Archivé"})
        loc.active = False
        with self.assertRaises(UserError):
            self.Location.create({"name": "archivé"})

    def test_create_different_names_ok(self):
        self.Location.create({"name": "Entrée"})
        self.Location.create({"name": "Sortie"})
