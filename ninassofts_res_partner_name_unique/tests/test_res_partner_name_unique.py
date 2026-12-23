# -*- coding: utf-8 -*-
# Part of SinasSofts. See LICENSE file for full copyright and licensing details.

from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged("post_install", "-at_install")
class TestResPartnerNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]

    def test_unique_name_allowed(self):
        self.Partner.create({"name": "Acme Corp"})
        self.Partner.create({"name": "Acme Inc"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Partner.create({"name": "Acme Corp"})
        with self.assertRaises(UserError):
            self.Partner.create({"name": "acme corp"})

    def test_duplicate_trimmed_blocked(self):
        self.Partner.create({"name": "Acme Corp"})
        with self.assertRaises(UserError):
            self.Partner.create({"name": "  Acme Corp  "})

    def test_empty_name_ignored(self):
        self.Partner.create({"name": ""})
        self.Partner.create({"name": "   "})

    def test_update_other_field_allowed(self):
        partner = self.Partner.create({"name": "Acme Corp"})
        partner.write({"email": "acme@example.com"})

    def test_update_name_to_duplicate_blocked(self):
        self.Partner.create({"name": "Acme Corp"})
        partner = self.Partner.create({"name": "Beta"})
        with self.assertRaises(UserError):
            partner.write({"name": "acme corp"})

    def test_archived_duplicate_blocked(self):
        original = self.Partner.create({"name": "Acme Corp"})
        original.write({"active": False})
        with self.assertRaises(UserError):
            self.Partner.create({"name": "acme corp"})

    def test_batch_duplicate_blocked(self):
        with self.assertRaises(UserError):
            self.Partner.create(
                [
                    {"name": "Acme Corp"},
                    {"name": "ACME CORP"},
                ]
            )
