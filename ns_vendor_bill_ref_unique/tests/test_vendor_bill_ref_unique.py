from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVendorBillRefUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref("base.main_company")
        cls.partner_a = cls.env["res.partner"].create({"name": "Vendor A"})
        cls.partner_b = cls.env["res.partner"].create({"name": "Vendor B"})
        cls.purchase_journal = cls.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", cls.company.id)],
            limit=1,
        )
        cls.expense_account = cls.env["account.account"].search(
            [
                ("account_type", "=", "expense"),
                ("company_ids", "in", cls.company.id),
            ],
            limit=1,
        )
        if not cls.expense_account:
            # Fallback for environments where company_ids is not the expected field.
            cls.expense_account = cls.env["account.account"].search(
                [("account_type", "=", "expense")],
                limit=1,
            )
        cls.company_b = cls.env["res.company"].create({"name": "Company B"})

    def _create_vendor_bill(self, partner, ref, move_type="in_invoice", company=None):
        company = company or self.company
        return self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "company_id": company.id,
                "journal_id": self.purchase_journal.id,
                "ref": ref,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Test line",
                            "quantity": 1,
                            "price_unit": 100.0,
                            "account_id": self.expense_account.id,
                        }
                    )
                ],
            }
        )

    def test_duplicate_ref_same_vendor_same_company_blocked(self):
        self._create_vendor_bill(self.partner_a, "INV-001")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.partner_a, "INV-001")

    def test_duplicate_ref_trim_case_insensitive_blocked(self):
        self._create_vendor_bill(self.partner_a, "  INV-001  ")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.partner_a, "inv-001")

    def test_empty_ref_is_ignored(self):
        self._create_vendor_bill(self.partner_a, False)
        self._create_vendor_bill(self.partner_a, "")
        self._create_vendor_bill(self.partner_a, "   ")
        # No exception expected.

    def test_same_ref_different_vendor_allowed(self):
        self._create_vendor_bill(self.partner_a, "INV-001")
        bill_b = self._create_vendor_bill(self.partner_b, "INV-001")
        self.assertTrue(bill_b)

    def test_same_ref_different_company_allowed(self):
        # Create a purchase journal for company B to allow move creation.
        journal_b = self.env["account.journal"].search(
            [("type", "=", "purchase"), ("company_id", "=", self.company_b.id)],
            limit=1,
        )
        if not journal_b:
            journal_b = self.env["account.journal"].create(
                {
                    "name": "Vendor Bills B",
                    "code": "VB2",
                    "type": "purchase",
                    "company_id": self.company_b.id,
                }
            )
        account_b = self.env["account.account"].search(
            [
                ("account_type", "=", "expense"),
                ("company_ids", "in", self.company_b.id),
            ],
            limit=1,
        )
        if not account_b:
            account_b = self.expense_account

        self._create_vendor_bill(self.partner_a, "INV-001", company=self.company)
        bill_b = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.partner_a.id,
                "company_id": self.company_b.id,
                "journal_id": journal_b.id,
                "ref": "INV-001",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Test line",
                            "quantity": 1,
                            "price_unit": 100.0,
                            "account_id": account_b.id,
                        }
                    )
                ],
            }
        )
        self.assertTrue(bill_b)

    def test_cancelled_move_is_ignored(self):
        bill = self._create_vendor_bill(self.partner_a, "INV-001")
        bill.button_cancel()
        # Same ref should be allowed because the existing one is cancelled.
        bill2 = self._create_vendor_bill(self.partner_a, "INV-001")
        self.assertTrue(bill2)

    def test_vendor_refund_is_controlled(self):
        self._create_vendor_bill(self.partner_a, "RINV-001", move_type="in_refund")
        with self.assertRaises(UserError):
            self._create_vendor_bill(self.partner_a, "RINV-001", move_type="in_invoice")

    def test_customer_invoice_not_controlled(self):
        # Customer invoices should not be blocked by this module.
        sale_journal = self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.company.id)],
            limit=1,
        )
        income_account = self.env["account.account"].search(
            [
                ("account_type", "=", "income"),
                ("company_ids", "in", self.company.id),
            ],
            limit=1,
        )
        if not income_account:
            income_account = self.env["account.account"].search(
                [("account_type", "=", "income")],
                limit=1,
            )
        move_vals = {
            "move_type": "out_invoice",
            "partner_id": self.partner_a.id,
            "company_id": self.company.id,
            "journal_id": sale_journal.id,
            "ref": "CUST-001",
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": "Test line",
                        "quantity": 1,
                        "price_unit": 100.0,
                        "account_id": income_account.id,
                    }
                )
            ],
        }
        inv1 = self.env["account.move"].create(move_vals)
        inv2 = self.env["account.move"].create(move_vals)
        self.assertTrue(inv1)
        self.assertTrue(inv2)
