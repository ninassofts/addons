from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVendorReferenceUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_model = cls.env["res.partner"]
        cls.move_model = cls.env["account.move"]

        cls.vendor_a = cls.partner_model.create(
            {"name": "Vendor A", "supplier_rank": 1}
        )
        cls.vendor_b = cls.partner_model.create(
            {"name": "Vendor B", "supplier_rank": 1}
        )
        cls.customer = cls.partner_model.create(
            {"name": "Customer C", "customer_rank": 1}
        )

    def _create_vendor_bill(self, vendor, ref, move_type="in_invoice"):
        return self.move_model.create(
            {
                "move_type": move_type,
                "partner_id": vendor.id,
                "ref": ref,
            }
        )

    def test_duplicate_same_vendor_blocked(self):
        self._create_vendor_bill(self.vendor_a, "INV-2026-001")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.vendor_a, "INV-2026-001")

    def test_duplicate_same_vendor_trimmed_match_blocked(self):
        self._create_vendor_bill(self.vendor_a, "INV-2026-002")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.vendor_a, "  INV-2026-002  ")

    def test_duplicate_different_vendor_allowed(self):
        self._create_vendor_bill(self.vendor_a, "INV-2026-003")
        bill_b = self._create_vendor_bill(self.vendor_b, "INV-2026-003")
        self.assertTrue(bill_b)

    def test_empty_reference_allowed(self):
        bill_1 = self._create_vendor_bill(self.vendor_a, False)
        bill_2 = self._create_vendor_bill(self.vendor_a, "")
        bill_3 = self._create_vendor_bill(self.vendor_a, "   ")
        self.assertTrue(bill_1)
        self.assertTrue(bill_2)
        self.assertTrue(bill_3)

    def test_customer_invoice_not_blocked(self):
        invoice_1 = self.move_model.create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "ref": "CUST-REF-001",
            }
        )
        invoice_2 = self.move_model.create(
            {
                "move_type": "out_invoice",
                "partner_id": self.customer.id,
                "ref": "CUST-REF-001",
            }
        )
        self.assertTrue(invoice_1)
        self.assertTrue(invoice_2)

    def test_vendor_refund_duplicate_blocked(self):
        self._create_vendor_bill(self.vendor_a, "RMA-001", move_type="in_refund")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.vendor_a, "RMA-001", move_type="in_refund")

    def test_cancelled_move_does_not_block(self):
        bill_1 = self._create_vendor_bill(self.vendor_a, "INV-2026-004")
        # Cancel the existing move; the duplicate should then be allowed.
        bill_1.button_cancel()
        bill_2 = self._create_vendor_bill(self.vendor_a, "INV-2026-004")
        self.assertTrue(bill_2)

    def test_duplicate_detected_on_write(self):
        self._create_vendor_bill(self.vendor_a, "INV-2026-005")
        bill_2 = self._create_vendor_bill(self.vendor_a, "INV-2026-006")
        with self.assertRaises(UserError):
            bill_2.write({"ref": "INV-2026-005"})
