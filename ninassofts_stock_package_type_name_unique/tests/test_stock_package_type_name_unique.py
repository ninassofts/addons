from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockPackageTypeNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.PackageType = cls.env["stock.package.type"]

    def test_create_unique_name_ok(self):
        package_type = self.PackageType.create({"name": "NST Unique Box A"})
        self.assertTrue(package_type.id)

    def test_create_duplicate_name_blocked(self):
        self.PackageType.create({"name": "NST Duplicate Box"})
        with self.assertRaises(UserError):
            self.PackageType.create({"name": "NST Duplicate Box"})

    def test_create_duplicate_name_case_insensitive_trimmed_blocked(self):
        self.PackageType.create({"name": "NST Case Box"})
        with self.assertRaises(UserError):
            self.PackageType.create({"name": "  nst case box  "})

    def test_write_duplicate_name_blocked(self):
        self.PackageType.create({"name": "NST Write Box A"})
        package_type = self.PackageType.create({"name": "NST Write Box B"})
        with self.assertRaises(UserError):
            package_type.write({"name": "nst write box a"})

    def test_duplicate_against_archived_record_blocked(self):
        package_type = self.PackageType.create({"name": "NST Archived Box"})
        if "active" in package_type._fields:
            package_type.write({"active": False})
            with self.assertRaises(UserError):
                self.PackageType.create({"name": "nst archived box"})
        else:
            # Defensive: model without active flag; uniqueness still applies.
            with self.assertRaises(UserError):
                self.PackageType.create({"name": "nst archived box"})
