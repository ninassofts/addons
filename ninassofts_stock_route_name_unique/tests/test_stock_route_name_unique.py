from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockRouteNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Route = cls.env["stock.route"].with_context(active_test=False)
        cls.route = cls.Route.create({"name": "NinasSofts Unique Route"})

    def test_unique_name_allowed(self):
        route = self.Route.create({"name": "NinasSofts Another Route"})
        self.assertTrue(route)

    def test_duplicate_name_blocked(self):
        with self.assertRaises(UserError):
            self.Route.create({"name": "NinasSofts Unique Route"})

    def test_duplicate_name_case_insensitive_blocked(self):
        with self.assertRaises(UserError):
            self.Route.create({"name": "ninassofts unique route"})

    def test_duplicate_name_trimmed_blocked(self):
        with self.assertRaises(UserError):
            self.Route.create({"name": "  NinasSofts Unique Route  "})

    def test_duplicate_name_on_write_blocked(self):
        other = self.Route.create({"name": "NinasSofts Write Route"})
        with self.assertRaises(UserError):
            other.write({"name": "NinasSofts Unique Route"})

    def test_duplicate_with_archived_route_blocked(self):
        archived = self.Route.create({"name": "NinasSofts Archived Route"})
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self.Route.create({"name": "ninassofts archived route"})
