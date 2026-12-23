from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleCustomerReferenceUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        partner_model = cls.env["res.partner"]
        cls.customer_a = partner_model.create({"name": "Customer A"})
        cls.customer_a_contact = partner_model.create(
            {
                "name": "Customer A Contact",
                "parent_id": cls.customer_a.id,
                "type": "contact",
            }
        )
        cls.customer_b = partner_model.create({"name": "Customer B"})

    def _create_order(self, partner, ref, **vals):
        payload = {
            "partner_id": partner.id,
            "client_order_ref": ref,
        }
        payload.update(vals)
        return self.env["sale.order"].create(payload)

    def test_unique_reference_same_customer_allowed_when_different(self):
        order_1 = self._create_order(self.customer_a, "PO-001")
        order_2 = self._create_order(self.customer_a, "PO-002")
        self.assertTrue(order_1)
        self.assertTrue(order_2)

    def test_duplicate_reference_same_customer_blocked(self):
        self._create_order(self.customer_a, "PO-100")
        with self.assertRaises(UserError):
            self._create_order(self.customer_a, "PO-100")

    def test_duplicate_reference_same_commercial_partner_blocked(self):
        self._create_order(self.customer_a, "PO-200")
        with self.assertRaises(UserError):
            self._create_order(self.customer_a_contact, "PO-200")

    def test_duplicate_reference_different_customer_allowed(self):
        self._create_order(self.customer_a, "PO-300")
        order_b = self._create_order(self.customer_b, "PO-300")
        self.assertEqual(order_b.client_order_ref, "PO-300")

    def test_empty_reference_allowed(self):
        order_1 = self._create_order(self.customer_a, False)
        order_2 = self._create_order(self.customer_a, "")
        order_3 = self._create_order(self.customer_a, "   ")
        self.assertFalse(order_1.client_order_ref)
        self.assertFalse(order_2.client_order_ref)
        self.assertEqual(order_3.client_order_ref, "   ")

    def test_trimmed_exact_match_blocked(self):
        self._create_order(self.customer_a, "PO-400")
        with self.assertRaises(UserError):
            self._create_order(self.customer_a, "  PO-400  ")

    def test_cancelled_order_does_not_block_reuse(self):
        cancelled = self._create_order(self.customer_a, "PO-500")
        cancelled.action_cancel()
        new_order = self._create_order(self.customer_a, "PO-500")
        self.assertEqual(new_order.client_order_ref, "PO-500")

    def test_write_to_duplicate_reference_blocked(self):
        self._create_order(self.customer_a, "PO-600")
        order_2 = self._create_order(self.customer_a, "PO-601")
        with self.assertRaises(UserError):
            order_2.write({"client_order_ref": "PO-600"})

    def test_copy_clears_customer_reference(self):
        order = self._create_order(self.customer_a, "PO-700")
        copied = order.copy()
        self.assertFalse(copied.client_order_ref)
