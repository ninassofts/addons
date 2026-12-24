from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductAttributeValueUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attribute = cls.env["product.attribute"]
        cls.Value = cls.env["product.attribute.value"]
        cls.attr_color = cls.Attribute.create({"name": "Color Test NS"})
        cls.attr_size = cls.Attribute.create({"name": "Size Test NS"})

    def test_unique_value_allowed(self):
        value = self.Value.create({
            "name": "Red",
            "attribute_id": self.attr_color.id,
        })
        self.assertTrue(value.id)

    def test_duplicate_value_blocked(self):
        self.Value.create({
            "name": "Blue",
            "attribute_id": self.attr_color.id,
        })
        with self.assertRaises(UserError):
            self.Value.create({
                "name": "Blue",
                "attribute_id": self.attr_color.id,
            })

    def test_duplicate_case_trim_blocked(self):
        self.Value.create({
            "name": "Green",
            "attribute_id": self.attr_color.id,
        })
        with self.assertRaises(UserError):
            self.Value.create({
                "name": "  green  ",
                "attribute_id": self.attr_color.id,
            })

    def test_same_name_other_attribute_allowed(self):
        self.Value.create({
            "name": "Large",
            "attribute_id": self.attr_color.id,
        })
        other = self.Value.create({
            "name": "Large",
            "attribute_id": self.attr_size.id,
        })
        self.assertTrue(other.id)

    def test_rename_to_duplicate_blocked(self):
        self.Value.create({
            "name": "Black",
            "attribute_id": self.attr_color.id,
        })
        value = self.Value.create({
            "name": "White",
            "attribute_id": self.attr_color.id,
        })
        with self.assertRaises(UserError):
            value.write({"name": " black "})

    def test_archived_duplicate_blocked(self):
        archived = self.Value.create({
            "name": "Yellow",
            "attribute_id": self.attr_color.id,
        })
        archived.action_archive()
        with self.assertRaises(UserError):
            self.Value.create({
                "name": "yellow",
                "attribute_id": self.attr_color.id,
            })
