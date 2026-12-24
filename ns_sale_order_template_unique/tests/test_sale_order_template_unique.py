from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleOrderTemplateUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B SOT"})
        cls.Template = cls.env["sale.order.template"]

    def test_unique_name_allowed(self):
        template = self.Template.create(
            {"name": "Standard Quote", "company_id": self.company_a.id}
        )
        self.assertTrue(template.id)

    def test_duplicate_name_blocked_same_company(self):
        self.Template.create({"name": "Standard Quote", "company_id": self.company_a.id})
        with self.assertRaises(ValidationError):
            self.Template.create(
                {"name": "Standard Quote", "company_id": self.company_a.id}
            )

    def test_duplicate_name_case_trim_blocked(self):
        self.Template.create({"name": "Standard Quote", "company_id": self.company_a.id})
        with self.assertRaises(ValidationError):
            self.Template.create(
                {"name": "  standard quote  ", "company_id": self.company_a.id}
            )

    def test_same_name_allowed_different_companies(self):
        self.Template.create({"name": "Shared Name", "company_id": self.company_a.id})
        template_b = self.Template.create(
            {"name": "Shared Name", "company_id": self.company_b.id}
        )
        self.assertTrue(template_b.id)

    def test_duplicate_blocked_both_without_company(self):
        self.Template.create({"name": "Global Quote", "company_id": False})
        with self.assertRaises(ValidationError):
            self.Template.create({"name": "Global Quote", "company_id": False})

    def test_same_name_allowed_company_vs_no_company(self):
        # PRD scope: blocked for same company or both without company.
        # A company-specific template and a global one are different scopes.
        self.Template.create({"name": "Mixed Scope Quote", "company_id": False})
        template_company = self.Template.create(
            {"name": "Mixed Scope Quote", "company_id": self.company_a.id}
        )
        self.assertTrue(template_company.id)

    def test_duplicate_blocked_on_write(self):
        self.Template.create({"name": "Quote A", "company_id": self.company_a.id})
        template_b = self.Template.create(
            {"name": "Quote B", "company_id": self.company_a.id}
        )
        with self.assertRaises(ValidationError):
            template_b.write({"name": " quote a "})

    def test_archived_duplicate_blocked(self):
        archived = self.Template.create(
            {"name": "Archived Quote", "company_id": self.company_a.id}
        )
        archived.write({"active": False})
        with self.assertRaises(ValidationError):
            self.Template.create(
                {"name": "archived quote", "company_id": self.company_a.id}
            )
