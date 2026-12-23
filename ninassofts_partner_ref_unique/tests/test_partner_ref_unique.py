from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPartnerRefUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"].with_context(active_test=False)

    def test_unique_ref_allowed(self):
        partner_a = self.Partner.create({"name": "Partner A", "ref": "REF-001"})
        partner_b = self.Partner.create({"name": "Partner B", "ref": "REF-002"})
        self.assertEqual(partner_a.ref, "REF-001")
        self.assertEqual(partner_b.ref, "REF-002")

    def test_empty_ref_allowed(self):
        partner_a = self.Partner.create({"name": "Partner Empty A", "ref": False})
        partner_b = self.Partner.create({"name": "Partner Empty B", "ref": False})
        partner_c = self.Partner.create({"name": "Partner Empty C", "ref": ""})
        self.assertFalse(partner_a.ref)
        self.assertFalse(partner_b.ref)
        self.assertIn(partner_c.ref, (False, ""))

    def test_whitespace_only_ref_allowed(self):
        partner_a = self.Partner.create({"name": "Partner Space A", "ref": "   "})
        partner_b = self.Partner.create({"name": "Partner Space B", "ref": "   "})
        self.assertTrue(partner_a.id)
        self.assertTrue(partner_b.id)

    def test_duplicate_ref_blocked_on_create(self):
        self.Partner.create({"name": "Partner C", "ref": "DUP-001"})
        with self.assertRaises(UserError):
            self.Partner.create({"name": "Partner D", "ref": "DUP-001"})

    def test_duplicate_ref_blocked_on_write(self):
        self.Partner.create({"name": "Partner E", "ref": "DUP-002"})
        partner = self.Partner.create({"name": "Partner F", "ref": "UNIQ-002"})
        with self.assertRaises(UserError):
            partner.write({"ref": "DUP-002"})

    def test_duplicate_ref_detected_against_archived_partner(self):
        archived = self.Partner.create(
            {"name": "Archived Partner", "ref": "ARC-001", "active": False}
        )
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.Partner.create({"name": "Active Partner", "ref": "ARC-001"})

    def test_duplicate_ref_detected_when_archived_partner_updated(self):
        self.Partner.create({"name": "Active Existing", "ref": "ARC-002"})
        archived = self.Partner.create(
            {"name": "Archived To Update", "ref": "ARC-OLD", "active": False}
        )
        with self.assertRaises(UserError):
            archived.write({"ref": "ARC-002"})

    def test_trimmed_exact_match_blocks_duplicate(self):
        self.Partner.create({"name": "Partner Trim A", "ref": "TRIM-001"})
        with self.assertRaises(UserError):
            self.Partner.create({"name": "Partner Trim B", "ref": "  TRIM-001  "})

    def test_same_partner_can_keep_its_ref(self):
        partner = self.Partner.create({"name": "Partner G", "ref": "KEEP-001"})
        partner.write({"ref": "KEEP-001"})
        self.assertEqual(partner.ref, "KEEP-001")
