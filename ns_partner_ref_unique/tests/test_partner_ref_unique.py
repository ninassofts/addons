from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerRefUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})

    def test_unique_ref_allowed(self):
        p1 = self.env["res.partner"].create({"name": "P1", "ref": "CUST-001"})
        p2 = self.env["res.partner"].create({"name": "P2", "ref": "CUST-002"})
        self.assertEqual(p1.ref, "CUST-001")
        self.assertEqual(p2.ref, "CUST-002")

    def test_duplicate_ref_blocked(self):
        self.env["res.partner"].create({"name": "P1", "ref": "DUP-001"})
        with self.assertRaises(UserError):
            self.env["res.partner"].create({"name": "P2", "ref": "DUP-001"})

    def test_duplicate_ref_case_insensitive_blocked(self):
        self.env["res.partner"].create({"name": "P1", "ref": "ABC-100"})
        with self.assertRaises(UserError):
            self.env["res.partner"].create({"name": "P2", "ref": "abc-100"})

    def test_duplicate_ref_trimmed_blocked(self):
        self.env["res.partner"].create({"name": "P1", "ref": "  TRIM-01  "})
        with self.assertRaises(UserError):
            self.env["res.partner"].create({"name": "P2", "ref": "TRIM-01"})

    def test_empty_ref_ignored(self):
        self.env["res.partner"].create({"name": "P1", "ref": False, "company_id": False})
        self.env["res.partner"].create({"name": "P2", "ref": False, "company_id": False})
        self.env["res.partner"].create({"name": "P3", "ref": "", "company_id": False})
        self.env["res.partner"].create({"name": "P4", "ref": "   ", "company_id": False})

    def test_same_ref_different_companies_allowed(self):
        p1 = self.env["res.partner"].create(
            {"name": "P1", "ref": "SHARED-REF", "company_id": self.company_a.id}
        )
        p2 = self.env["res.partner"].create(
            {"name": "P2", "ref": "SHARED-REF", "company_id": self.company_b.id}
        )
        self.assertEqual((p1.ref or "").strip(), (p2.ref or "").strip())

    def test_same_ref_same_company_blocked(self):
        self.env["res.partner"].create(
            {"name": "P1", "ref": "COMP-REF", "company_id": self.company_a.id}
        )
        with self.assertRaises(UserError):
            self.env["res.partner"].create(
                {"name": "P2", "ref": "COMP-REF", "company_id": self.company_a.id}
            )

    def test_same_ref_shared_and_company_blocked(self):
        # Shared (no company) conflicts with company-specific to avoid ambiguity.
        self.env["res.partner"].create({"name": "P1", "ref": "MIX-REF", "company_id": False})
        with self.assertRaises(UserError):
            self.env["res.partner"].create(
                {"name": "P2", "ref": "MIX-REF", "company_id": self.company_a.id}
            )

    def test_same_ref_company_then_shared_blocked(self):
        self.env["res.partner"].create(
            {"name": "P1", "ref": "MIX-REF-2", "company_id": self.company_a.id}
        )
        with self.assertRaises(UserError):
            self.env["res.partner"].create({"name": "P2", "ref": "MIX-REF-2", "company_id": False})

    def test_duplicate_ref_archived_partner_blocked(self):
        archived = self.env["res.partner"].create(
            {"name": "Archived", "ref": "ARCH-1", "company_id": False}
        )
        archived.action_archive()
        with self.assertRaises(UserError):
            self.env["res.partner"].create({"name": "P2", "ref": "ARCH-1", "company_id": False})

    def test_duplicate_on_write_blocked(self):
        self.env["res.partner"].create({"name": "P1", "ref": "WR-001", "company_id": False})
        p2 = self.env["res.partner"].create({"name": "P2", "ref": "WR-002", "company_id": False})
        with self.assertRaises(UserError):
            p2.write({"ref": "WR-001"})
