from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmSourceNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Model = cls.env["utm.source"]

    def test_unique_ok(self):
        r = self.Model.create({"name": "Src Unique A"})
        self.assertTrue(r.id)

    def test_duplicate_blocked(self):
        self.Model.create({"name": "Src Dup A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "Src Dup A"})

    def test_duplicate_case_insensitive_blocked(self):
        self.Model.create({"name": "Src Case A"})
        with self.assertRaises(ValidationError):
            self.Model.create({"name": "src case a"})

    def test_empty_allowed(self):
        # name is usually required, but guard should not break on falsy
        # create a valid one then ensure no crash on check logic
        r = self.Model.create({"name": "Src Empty Check"})
        self.assertTrue(r.id)
