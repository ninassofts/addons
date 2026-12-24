from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPackageTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env["res.company"].create({"name": "NS Company A"})
        cls.company_b = cls.env["res.company"].create({"name": "NS Company B"})
        cls.PackageType = cls.env["stock.package.type"].with_context(active_test=False)

    def test_unique_name_same_company_allowed(self):
        self.PackageType.create({"name": "NS Box A", "company_id": self.company_a.id})
        other = self.PackageType.create({"name": "NS Box B", "company_id": self.company_a.id})
        self.assertTrue(other.id)

    def test_duplicate_blocked_same_company(self):
        self.PackageType.create({"name": "NS Pallet", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.PackageType.create({"name": "NS Pallet", "company_id": self.company_a.id})

    def test_duplicate_blocked_case_and_trim(self):
        self.PackageType.create({"name": "NS Crate", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            self.PackageType.create({"name": "  ns crate  ", "company_id": self.company_a.id})

    def test_same_name_allowed_different_companies(self):
        self.PackageType.create({"name": "NS Euro Box", "company_id": self.company_a.id})
        other = self.PackageType.create({"name": "NS Euro Box", "company_id": self.company_b.id})
        self.assertTrue(other.id)

    def test_duplicate_blocked_both_without_company(self):
        self.PackageType.create({"name": "NS Shared Box", "company_id": False})
        with self.assertRaises(UserError):
            self.PackageType.create({"name": "  ns shared box  ", "company_id": False})

    def test_duplicate_blocked_on_write(self):
        self.PackageType.create({"name": "NS Existing", "company_id": self.company_a.id})
        to_rename = self.PackageType.create({"name": "NS Other", "company_id": self.company_a.id})
        with self.assertRaises(UserError):
            to_rename.write({"name": "ns existing"})
