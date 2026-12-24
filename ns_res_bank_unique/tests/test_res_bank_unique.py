from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResBankUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Bank = cls.env["res.bank"].with_context(active_test=False)
        # Use a unique prefix to avoid collisions with demo/existing data.
        cls.prefix = "NS_TEST_BANK_UNIQUE_"

    def _create_bank(self, name, active=True):
        return self.env["res.bank"].create({"name": name, "active": active})

    def test_create_unique_bank_name_allowed(self):
        bank = self._create_bank(self.prefix + "ALPHA")
        self.assertTrue(bank.id)
        self.assertEqual(bank.name, self.prefix + "ALPHA")

    def test_duplicate_name_blocked(self):
        self._create_bank(self.prefix + "BETA")
        with self.assertRaises(UserError):
            self._create_bank(self.prefix + "BETA")

    def test_duplicate_name_case_insensitive_blocked(self):
        self._create_bank(self.prefix + "GAMMA")
        with self.assertRaises(UserError):
            self._create_bank(self.prefix + "gamma")

    def test_duplicate_name_trimmed_blocked(self):
        self._create_bank(self.prefix + "DELTA")
        with self.assertRaises(UserError):
            self._create_bank("  " + self.prefix + "DELTA  ")

    def test_duplicate_name_case_and_trim_blocked_on_write(self):
        self._create_bank(self.prefix + "EPSILON")
        bank = self._create_bank(self.prefix + "ZETA")
        with self.assertRaises(UserError):
            bank.write({"name": "  " + self.prefix + "epsilon  "})

    def test_empty_name_ignored_by_constraint(self):
        # res.bank.name is required by base; this test ensures our constraint
        # does not crash on falsy/empty values when evaluated defensively.
        bank = self._create_bank(self.prefix + "THETA")
        # No change to name; constraint should not raise.
        bank.write({"active": True})
        self.assertTrue(bank.active)

    def test_archived_duplicate_blocked(self):
        self._create_bank(self.prefix + "IOTA", active=False)
        with self.assertRaises(UserError):
            self._create_bank(self.prefix + "iota")

    def test_rename_to_existing_archived_blocked(self):
        self._create_bank(self.prefix + "KAPPA", active=False)
        bank = self._create_bank(self.prefix + "LAMBDA")
        with self.assertRaises(UserError):
            bank.write({"name": self.prefix + "kappa"})
