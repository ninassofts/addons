from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetServiceTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ServiceType = cls.env["fleet.service.type"]

    def test_create_unique_name_ok(self):
        service_type = self.ServiceType.create({
            "name": "Oil Change",
            "category": "service",
        })
        self.assertTrue(service_type.id)

    def test_duplicate_name_blocked(self):
        self.ServiceType.create({"name": "Oil Change", "category": "service"})
        with self.assertRaises(UserError):
            self.ServiceType.create({"name": "Oil Change", "category": "service"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.ServiceType.create({"name": "Oil Change", "category": "service"})
        with self.assertRaises(UserError):
            self.ServiceType.create({"name": "oil change", "category": "service"})

    def test_duplicate_name_trim_blocked(self):
        self.ServiceType.create({"name": "Oil Change", "category": "service"})
        with self.assertRaises(UserError):
            self.ServiceType.create({"name": "  Oil Change  ", "category": "service"})

    def test_same_name_different_category_allowed(self):
        service = self.ServiceType.create({"name": "Inspection", "category": "service"})
        contract = self.ServiceType.create({"name": "Inspection", "category": "contract"})
        self.assertTrue(service.id)
        self.assertTrue(contract.id)
        self.assertNotEqual(service.category, contract.category)

    def test_write_to_duplicate_blocked(self):
        self.ServiceType.create({"name": "Tire Rotation", "category": "service"})
        other = self.ServiceType.create({"name": "Brake Check", "category": "service"})
        with self.assertRaises(UserError):
            other.write({"name": "tire rotation"})

    def test_duplicate_within_same_create_batch_blocked(self):
        with self.assertRaises(UserError):
            self.ServiceType.create([
                {"name": "Wash", "category": "service"},
                {"name": " wash ", "category": "service"},
            ])

    def test_duplicate_check_uses_active_test_false_context(self):
        # Defensive requirement: the search must not rely on active_test=True.
        # fleet.service.type has no active field in standard Odoo 18, but the
        # constraint explicitly uses active_test=False.
        self.ServiceType.create({"name": "Battery", "category": "service"})
        with self.assertRaises(UserError):
            self.ServiceType.with_context(active_test=True).create({
                "name": " battery ",
                "category": "service",
            })
