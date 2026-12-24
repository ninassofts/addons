from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductRemovalUnique(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Removal = cls.env["product.removal"].with_context(active_test=False)

    def test_unique_name_allowed(self):
        removal = self.Removal.create({"name": "FIFO NS Test Unique", "method": "fifo"})
        self.assertTrue(removal.id)

    def test_duplicate_name_blocked(self):
        self.Removal.create({"name": "LIFO NS Test", "method": "lifo"})
        with self.assertRaises(UserError):
            self.Removal.create({"name": "LIFO NS Test", "method": "lifo"})

    def test_duplicate_name_case_insensitive_blocked(self):
        self.Removal.create({"name": "Fefo NS Test", "method": "fefo"})
        with self.assertRaises(UserError):
            self.Removal.create({"name": "fefo ns test", "method": "fefo"})

    def test_duplicate_name_trimmed_blocked(self):
        self.Removal.create({"name": "Closest NS Test", "method": "closest"})
        with self.assertRaises(UserError):
            self.Removal.create({"name": "  Closest NS Test  ", "method": "closest"})

    def test_duplicate_name_on_write_blocked(self):
        self.Removal.create({"name": "Write NS Test A", "method": "fifo"})
        rec = self.Removal.create({"name": "Write NS Test B", "method": "fifo"})
        with self.assertRaises(UserError):
            rec.write({"name": "write ns test a"})
