from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMaintenanceEquipmentCategoryNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["maintenance.equipment.category"].with_context(active_test=False)
        cls.category = cls.Category.create({"name": "NS Unique Pumps"})

    def test_create_unique_name_ok(self):
        category = self.Category.create({"name": "NS Unique Compressors"})
        self.assertTrue(category.id)

    def test_create_duplicate_name_blocked(self):
        with self.assertRaises(UserError):
            self.Category.create({"name": "NS Unique Pumps"})

    def test_create_duplicate_name_case_insensitive_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.Category.create({"name": "  ns unique pumps  "})

    def test_write_duplicate_name_blocked(self):
        category = self.Category.create({"name": "NS Unique Motors"})
        with self.assertRaises(UserError):
            category.write({"name": "NS UNIQUE PUMPS"})

    def test_rename_to_unique_name_ok(self):
        category = self.Category.create({"name": "NS Unique Generators"})
        category.write({"name": "NS Unique Generators Renamed"})
        self.assertEqual(category.name, "NS Unique Generators Renamed")

    def test_rename_same_name_trimmed_case_ok(self):
        self.category.write({"name": "  NS UNIQUE PUMPS  "})
        self.assertEqual(self.category.name, "  NS UNIQUE PUMPS  ")

    def test_create_batch_duplicate_blocked(self):
        with self.assertRaises(UserError):
            self.Category.create([
                {"name": "NS Unique Batch A"},
                {"name": "ns unique batch a"},
            ])

