from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSmsTemplateUniqueName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sms_model = cls.env["ir.model"].search(
            [("is_mail_thread_sms", "=", True), ("transient", "=", False)],
            limit=1,
        )
        # Fallback for minimal environments: any non-transient model.
        if not cls.sms_model:
            cls.sms_model = cls.env["ir.model"].search([("transient", "=", False)], limit=1)
        cls.model_id = cls.sms_model.id

    def _create_template(self, name, body="Test body"):
        return self.env["sms.template"].create({
            "name": name,
            "model_id": self.model_id,
            "body": body,
        })

    def test_unique_name_allowed(self):
        tpl = self._create_template("Appointment Reminder")
        self.assertTrue(tpl.id)

    def test_duplicate_name_blocked(self):
        self._create_template("Promo Alert")
        with self.assertRaises(UserError):
            self._create_template("Promo Alert")

    def test_duplicate_name_case_insensitive_blocked(self):
        self._create_template("Delivery Update")
        with self.assertRaises(UserError):
            self._create_template("delivery update")

    def test_duplicate_name_trimmed_blocked(self):
        self._create_template("Order Confirmation")
        with self.assertRaises(UserError):
            self._create_template("  Order Confirmation  ")

    def test_duplicate_name_case_and_trim_blocked_on_write(self):
        self._create_template("Pickup Notice")
        tpl = self._create_template("Another Name")
        with self.assertRaises(UserError):
            tpl.write({"name": "  pickup notice  "})

    def test_empty_name_ignored(self):
        # Name is not required in core sms.template; empty names must not trigger uniqueness.
        tpl = self._create_template(False)
        tpl2 = self._create_template("")
        tpl3 = self._create_template("   ")
        self.assertTrue(tpl.id)
        self.assertTrue(tpl2.id)
        self.assertTrue(tpl3.id)
