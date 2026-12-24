from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMrpLossReasonUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Loss = cls.env["mrp.workcenter.productivity.loss"]
        cls.loss_type = cls.env["mrp.workcenter.productivity.loss.type"].search([], limit=1)
        if not cls.loss_type:
            cls.loss_type = cls.env["mrp.workcenter.productivity.loss.type"].create(
                {"loss_type": "availability"}
            )

    def _create(self, name):
        return self.Loss.create({"name": name, "loss_id": self.loss_type.id})

    def test_unique_name_ok(self):
        rec = self._create("Breakdown A")
        self.assertTrue(rec)

    def test_duplicate_exact_blocked(self):
        self._create("Material Shortage")
        with self.assertRaises(UserError):
            self._create("Material Shortage")

    def test_duplicate_case_trim_blocked(self):
        self._create("Power Cut")
        with self.assertRaises(UserError):
            self._create("  power   cut  ")

    def test_rename_to_duplicate_blocked(self):
        self._create("Maintenance")
        rec = self._create("Setup")
        with self.assertRaises(UserError):
            rec.write({"name": " maintenance "})
