from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetVehicleModelUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.brand_a = cls.env["fleet.vehicle.model.brand"].create({"name": "Brand A"})
        cls.brand_b = cls.env["fleet.vehicle.model.brand"].create({"name": "Brand B"})

    def test_unique_name_same_brand_allowed_when_different(self):
        model = self.env["fleet.vehicle.model"].create(
            {"name": "Model X", "brand_id": self.brand_a.id}
        )
        self.assertTrue(model.id)

    def test_duplicate_name_same_brand_blocked(self):
        self.env["fleet.vehicle.model"].create(
            {"name": "Model One", "brand_id": self.brand_a.id}
        )
        with self.assertRaises(UserError):
            self.env["fleet.vehicle.model"].create(
                {"name": "Model One", "brand_id": self.brand_a.id}
            )

    def test_duplicate_name_same_brand_case_trim_blocked(self):
        self.env["fleet.vehicle.model"].create(
            {"name": "  CivIc  ", "brand_id": self.brand_a.id}
        )
        with self.assertRaises(UserError):
            self.env["fleet.vehicle.model"].create(
                {"name": "civic", "brand_id": self.brand_a.id}
            )

    def test_same_name_other_brand_allowed(self):
        self.env["fleet.vehicle.model"].create(
            {"name": "Shared Name", "brand_id": self.brand_a.id}
        )
        other = self.env["fleet.vehicle.model"].create(
            {"name": "Shared Name", "brand_id": self.brand_b.id}
        )
        self.assertTrue(other.id)

    def test_duplicate_against_archived_model_blocked(self):
        archived = self.env["fleet.vehicle.model"].create(
            {"name": "Archived Model", "brand_id": self.brand_a.id}
        )
        archived.action_archive()
        with self.assertRaises(UserError):
            self.env["fleet.vehicle.model"].create(
                {"name": "archived model", "brand_id": self.brand_a.id}
            )

    def test_rename_to_duplicate_blocked(self):
        self.env["fleet.vehicle.model"].create(
            {"name": "Alpha", "brand_id": self.brand_a.id}
        )
        model = self.env["fleet.vehicle.model"].create(
            {"name": "Beta", "brand_id": self.brand_a.id}
        )
        with self.assertRaises(UserError):
            model.write({"name": " alpha "})
