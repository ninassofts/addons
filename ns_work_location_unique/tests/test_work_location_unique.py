from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWorkLocationUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Company B (WL Unique Test)"})
        cls.Location = cls.env["hr.work.location"]

    def test_create_unique_location_allowed(self):
        location = self.Location.create(
            {
                "name": "Main Office",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        self.assertTrue(location)

    def test_duplicate_name_blocked_same_company(self):
        self.Location.create(
            {
                "name": "Headquarters",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        with self.assertRaises(UserError):
            self.Location.create(
                {
                    "name": "Headquarters",
                    "company_id": self.company.id,
                    "address_id": self.company.partner_id.id,
                }
            )

    def test_duplicate_name_blocked_case_insensitive_trimmed(self):
        self.Location.create(
            {
                "name": "  Branch Office  ",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        with self.assertRaises(UserError):
            self.Location.create(
                {
                    "name": "branch office",
                    "company_id": self.company.id,
                    "address_id": self.company.partner_id.id,
                }
            )

    def test_duplicate_name_blocked_when_existing_archived(self):
        archived = self.Location.create(
            {
                "name": "Warehouse",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self.Location.create(
                {
                    "name": "warehouse",
                    "company_id": self.company.id,
                    "address_id": self.company.partner_id.id,
                }
            )

    def test_same_name_allowed_in_different_companies(self):
        self.Location.create(
            {
                "name": "Remote",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        location_b = self.Location.create(
            {
                "name": "Remote",
                "company_id": self.company_b.id,
                "address_id": self.company_b.partner_id.id,
            }
        )
        self.assertTrue(location_b)

    def test_rename_to_duplicate_blocked(self):
        self.Location.create(
            {
                "name": "Site A",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        location_b = self.Location.create(
            {
                "name": "Site B",
                "company_id": self.company.id,
                "address_id": self.company.partner_id.id,
            }
        )
        with self.assertRaises(UserError):
            location_b.write({"name": "site a"})

    def test_duplicate_in_same_batch_create_blocked(self):
        with self.assertRaises(UserError):
            self.Location.create(
                [
                    {
                        "name": "Batch Office",
                        "company_id": self.company.id,
                        "address_id": self.company.partner_id.id,
                    },
                    {
                        "name": " batch office ",
                        "company_id": self.company.id,
                        "address_id": self.company.partner_id.id,
                    },
                ]
            )
