# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPaymentTermNameUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.PaymentTerm = cls.env["account.payment.term"]
        cls.company = cls.env.company
        # Use a dedicated prefix to avoid collisions with demo/standard data.
        cls.term = cls.PaymentTerm.create({
            "name": "NS Unique Term A",
            "company_id": cls.company.id,
        })

    def test_create_unique_name_ok(self):
        term = self.PaymentTerm.create({
            "name": "NS Unique Term B",
            "company_id": cls.company.id,
        })
        self.assertTrue(term.id)

    def test_create_duplicate_name_blocked(self):
        with self.assertRaises(UserError):
            self.PaymentTerm.create({
                "name": "NS Unique Term A",
                "company_id": self.company.id,
            })

    def test_create_duplicate_name_case_insensitive_blocked(self):
        with self.assertRaises(UserError):
            self.PaymentTerm.create({
                "name": "ns unique term a",
                "company_id": self.company.id,
            })

    def test_create_duplicate_name_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.PaymentTerm.create({
                "name": "  NS Unique Term A  ",
                "company_id": self.company.id,
            })

    def test_write_duplicate_name_blocked(self):
        other = self.PaymentTerm.create({
            "name": "NS Unique Term C",
            "company_id": self.company.id,
        })
        with self.assertRaises(UserError):
            other.write({"name": "NS Unique Term A"})

    def test_write_same_record_keeps_name(self):
        # Renaming a record to its own normalized name must not self-collide.
        self.term.write({"name": "  NS Unique Term A  "})
        self.assertEqual((self.term.name or "").strip(), "NS Unique Term A")

    def test_duplicate_archived_term_blocked(self):
        archived = self.PaymentTerm.create({
            "name": "NS Unique Archived Term",
            "company_id": self.company.id,
        })
        archived.action_archive()
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.PaymentTerm.create({
                "name": "ns unique archived term",
                "company_id": self.company.id,
            })

    def test_same_name_different_company_allowed(self):
        other_company = self.env["res.company"].create({"name": "NS Other Company"})
        term = self.PaymentTerm.create({
            "name": "NS Unique Term A",
            "company_id": other_company.id,
        })
        self.assertTrue(term.id)
