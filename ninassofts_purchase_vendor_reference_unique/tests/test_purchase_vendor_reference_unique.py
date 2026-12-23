from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPurchaseVendorReferenceUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor_a = cls.env["res.partner"].create(
            {
                "name": "Vendor A",
                "supplier_rank": 1,
            }
        )
        cls.vendor_b = cls.env["res.partner"].create(
            {
                "name": "Vendor B",
                "supplier_rank": 1,
            }
        )

    def _create_po(self, partner, partner_ref=False, **vals):
        data = {
            "partner_id": partner.id,
            "partner_ref": partner_ref,
        }
        data.update(vals)
        return self.env["purchase.order"].create(data)

    def test_unique_vendor_reference_allowed(self):
        po1 = self._create_po(self.vendor_a, "REF-001")
        po2 = self._create_po(self.vendor_a, "REF-002")
        self.assertEqual(po1.partner_ref, "REF-001")
        self.assertEqual(po2.partner_ref, "REF-002")

    def test_duplicate_same_vendor_blocked(self):
        self._create_po(self.vendor_a, "REF-001")
        with self.assertRaises(UserError):
            self._create_po(self.vendor_a, "REF-001")

    def test_duplicate_same_vendor_trimmed_blocked(self):
        self._create_po(self.vendor_a, "REF-001")
        with self.assertRaises(UserError):
            self._create_po(self.vendor_a, "  REF-001  ")

    def test_different_vendor_same_reference_allowed(self):
        po1 = self._create_po(self.vendor_a, "REF-001")
        po2 = self._create_po(self.vendor_b, "REF-001")
        self.assertEqual(po1.partner_ref, "REF-001")
        self.assertEqual(po2.partner_ref, "REF-001")

    def test_empty_reference_allowed(self):
        po1 = self._create_po(self.vendor_a, False)
        po2 = self._create_po(self.vendor_a, False)
        self.assertFalse(po1.partner_ref)
        self.assertFalse(po2.partner_ref)

    def test_duplicate_blocked_on_write(self):
        self._create_po(self.vendor_a, "REF-001")
        po2 = self._create_po(self.vendor_a, "REF-002")
        with self.assertRaises(UserError):
            po2.write({"partner_ref": "REF-001"})

    def test_same_commercial_partner_blocked(self):
        contact = self.env["res.partner"].create(
            {
                "name": "Vendor A - Billing",
                "parent_id": self.vendor_a.id,
                "type": "invoice",
            }
        )
        self._create_po(self.vendor_a, "REF-001")
        with self.assertRaises(UserError):
            self._create_po(contact, "REF-001")

    def test_cancelled_order_does_not_block(self):
        po1 = self._create_po(self.vendor_a, "REF-001")
        po1.button_cancel()
        po2 = self._create_po(self.vendor_a, "REF-001")
        self.assertEqual(po2.partner_ref, "REF-001")
