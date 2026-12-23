from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProductAttributeNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attribute = cls.env["product.attribute"].with_context(active_test=False)

    def _create_attribute(self, name, **vals):
        payload = {"name": name, "create_variant": "no_variant"}
        payload.update(vals)
        return self.Attribute.create(payload)

    def test_create_unique_name_ok(self):
        attribute = self._create_attribute("NSS Unique Color")
        self.assertTrue(attribute.id)

    def test_create_duplicate_name_blocked(self):
        self._create_attribute("NSS Size")
        with self.assertRaises(UserError):
            self._create_attribute("NSS Size")

    def test_create_duplicate_name_case_insensitive_blocked(self):
        self._create_attribute("NSS Material")
        with self.assertRaises(UserError):
            self._create_attribute("nss material")

    def test_create_duplicate_name_trimmed_blocked(self):
        self._create_attribute("NSS Finish")
        with self.assertRaises(UserError):
            self._create_attribute("  NSS Finish  ")

    def test_write_to_duplicate_name_blocked(self):
        self._create_attribute("NSS Origin")
        attribute = self._create_attribute("NSS Destination")
        with self.assertRaises(UserError):
            attribute.write({"name": "nss origin"})

    def test_write_same_record_same_name_ok(self):
        attribute = self._create_attribute("NSS Same")
        attribute.write({"name": "NSS Same"})
        self.assertEqual(attribute.name, "NSS Same")

    def test_duplicate_check_ignores_archived_target_defensively(self):
        # product.attribute may not expose 'active' on all deployments; only run
        # this defensive case when the field exists.
        if "active" not in self.Attribute._fields:
            self.skipTest("product.attribute has no 'active' field on this version")

        archived = self._create_attribute("NSS Archived")
        archived.write({"active": False})
        with self.assertRaises(UserError):
            self._create_attribute("nss archived")
