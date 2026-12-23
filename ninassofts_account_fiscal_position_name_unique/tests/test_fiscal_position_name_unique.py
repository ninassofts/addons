from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFiscalPositionNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.fp = cls.env["account.fiscal.position"].create(
            {
                "name": "NinasSofts Unique FP Test",
                "company_id": cls.company.id,
            }
        )

    def test_unique_name_allowed(self):
        other = self.env["account.fiscal.position"].create(
            {
                "name": "NinasSofts Unique FP Test Other",
                "company_id": self.company.id,
            }
        )
        self.assertTrue(other.id)

    def test_duplicate_name_blocked(self):
        with self.assertRaises(UserError):
            self.env["account.fiscal.position"].create(
                {
                    "name": "NinasSofts Unique FP Test",
                    "company_id": self.company.id,
                }
            )

    def test_duplicate_name_case_insensitive_and_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.env["account.fiscal.position"].create(
                {
                    "name": "  ninassofts unique fp test  ",
                    "company_id": self.company.id,
                }
            )

    def test_duplicate_name_on_write_blocked(self):
        other = self.env["account.fiscal.position"].create(
            {
                "name": "NinasSofts FP Write Target",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(UserError):
            other.write({"name": "nInAsSoFtS UNIQUE FP TEST"})

    def test_duplicate_name_archived_blocked(self):
        archived = self.env["account.fiscal.position"].create(
            {
                "name": "NinasSofts FP Archived",
                "company_id": self.company.id,
                "active": False,
            }
        )
        self.assertFalse(archived.active)
        with self.assertRaises(UserError):
            self.env["account.fiscal.position"].create(
                {
                    "name": "NinasSofts FP Archived",
                    "company_id": self.company.id,
                }
            )

    def test_same_name_different_company_allowed(self):
        company_2 = self.env["res.company"].create({"name": "NinasSofts Test Company 2"})
        other = self.env["account.fiscal.position"].create(
            {
                "name": "NinasSofts Unique FP Test",
                "company_id": company_2.id,
            }
        )
        self.assertTrue(other.id)
