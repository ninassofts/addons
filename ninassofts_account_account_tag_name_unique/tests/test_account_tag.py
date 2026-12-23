# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountTagNameUnique(TransactionCase):
    """Tests de la contrainte d'unicité du nom des tags comptables."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["account.account.tag"]

    def test_create_unique_name_ok(self):
        tag = self.Tag.create({"name": "Charges Personnel"})
        self.assertEqual(tag.name, "Charges Personnel")

    def test_create_duplicate_exact_blocked(self):
        self.Tag.create({"name": "Charges Personnel"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "Charges Personnel"})

    def test_create_duplicate_case_insensitive_blocked(self):
        self.Tag.create({"name": "Charges Personnel"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "charges personnel"})

    def test_create_duplicate_with_spaces_blocked(self):
        self.Tag.create({"name": "Charges Personnel"})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "  Charges Personnel  "})

    def test_create_duplicate_including_archived_blocked(self):
        tag = self.Tag.create({"name": "Charges Archivées"})
        tag.write({"active": False})
        with self.assertRaises(UserError):
            self.Tag.create({"name": "Charges Archivées"})

    def test_write_duplicate_blocked(self):
        tag_a = self.Tag.create({"name": "Tag A"})
        tag_b = self.Tag.create({"name": "Tag B"})
        with self.assertRaises(UserError):
            tag_b.write({"name": "Tag A"})

    def test_different_names_coexist(self):
        self.Tag.create({"name": "Tag A"})
        self.Tag.create({"name": "Tag B"})
        self.assertEqual(
            self.Tag.search_count([("name", "in", ["Tag A", "Tag B"])]),
            2,
        )
