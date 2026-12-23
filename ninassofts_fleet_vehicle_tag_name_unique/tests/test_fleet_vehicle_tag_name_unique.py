from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetVehicleTagNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tag = cls.env["fleet.vehicle.tag"]

    def test_create_unique_tag_ok(self):
        tag = self.Tag.create({"name": "NS Unique Tag A"})
        self.assertTrue(tag.id)
        self.assertEqual(tag.name, "NS Unique Tag A")

    def test_create_duplicate_tag_blocked(self):
        self.Tag.create({"name": "NS Duplicate Tag"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "NS Duplicate Tag"})

    def test_create_duplicate_tag_case_insensitive_blocked(self):
        self.Tag.create({"name": "NS Case Tag"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "ns case tag"})

    def test_create_duplicate_tag_trimmed_blocked(self):
        self.Tag.create({"name": "NS Trim Tag"})
        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "  NS Trim Tag  "})

    def test_write_duplicate_blocked(self):
        self.Tag.create({"name": "NS Write Original"})
        tag = self.Tag.create({"name": "NS Write Other"})
        with self.assertRaises(ValidationError):
            tag.write({"name": "ns write original"})

    def test_duplicate_against_archived_tag_blocked(self):
        tag = self.Tag.create({"name": "NS Archived Tag"})
        if "active" in self.Tag._fields:
            tag.write({"active": False})
            # Ensure the archived record is not found by default searches.
            self.assertFalse(self.Tag.search([("id", "=", tag.id)]))
        else:
            # Model has no active field; the constraint still searches with
            # active_test=False defensively. Keep the record as-is.
            self.assertTrue(tag.exists())

        with self.assertRaises(ValidationError):
            self.Tag.create({"name": "  ns archived tag  "})
