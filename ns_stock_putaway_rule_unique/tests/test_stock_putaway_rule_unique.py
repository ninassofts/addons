from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockPutawayRuleUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rule = cls.env["stock.putaway.rule"]
        cls.Location = cls.env["stock.location"]
        cls.loc_in = cls.Location.create({"name": "Shelf A", "usage": "internal"})
        cls.loc_in2 = cls.Location.create({"name": "Shelf B", "usage": "internal"})
        cls.product = cls.env["product.product"].create({"name": "Test Product"})

    def test_unique_name_ok(self):
        rule = self.Rule.create(
            {"name": "Fast movers", "location_in_id": self.loc_in.id, "product_id": self.product.id}
        )
        self.assertTrue(rule)

    def test_duplicate_same_location_blocked(self):
        self.Rule.create(
            {"name": "Slow movers", "location_in_id": self.loc_in.id, "product_id": self.product.id}
        )
        with self.assertRaises(UserError):
            self.Rule.create(
                {"name": " slow movers ", "location_in_id": self.loc_in.id, "product_id": self.product.id}
            )

    def test_same_name_other_location_allowed(self):
        self.Rule.create(
            {"name": "Heavy items", "location_in_id": self.loc_in.id, "product_id": self.product.id}
        )
        rule = self.Rule.create(
            {"name": "Heavy items", "location_in_id": self.loc_in2.id, "product_id": self.product.id}
        )
        self.assertTrue(rule)

    def test_rename_to_duplicate_blocked(self):
        self.Rule.create(
            {"name": "Returns", "location_in_id": self.loc_in.id, "product_id": self.product.id}
        )
        rule = self.Rule.create(
            {"name": "Others", "location_in_id": self.loc_in.id, "product_id": self.product.id}
        )
        with self.assertRaises(UserError):
            rule.write({"name": "RETURNS"})
