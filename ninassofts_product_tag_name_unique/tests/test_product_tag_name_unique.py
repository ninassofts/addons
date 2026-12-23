from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductTagNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["product.tag"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Tag Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Tag Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Tag Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Tag Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "tag case a"})
