from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestResumeLineTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ResumeLineType = cls.env["hr.resume.line.type"].with_context(active_test=False)

    def test_create_unique_name_ok(self):
        rec = self.ResumeLineType.create({"name": "Certification Unique Test"})
        self.assertTrue(rec)

    def test_create_duplicate_name_blocked(self):
        self.ResumeLineType.create({"name": "Certification Dup Test"})
        with self.assertRaises(UserError):
            self.ResumeLineType.create({"name": "Certification Dup Test"})

    def test_create_duplicate_name_case_insensitive_blocked(self):
        self.ResumeLineType.create({"name": "Case Test Type"})
        with self.assertRaises(UserError):
            self.ResumeLineType.create({"name": "case test type"})

    def test_create_duplicate_name_trimmed_blocked(self):
        self.ResumeLineType.create({"name": "Trim Test Type"})
        with self.assertRaises(UserError):
            self.ResumeLineType.create({"name": "  Trim Test Type  "})

    def test_write_to_duplicate_name_blocked(self):
        self.ResumeLineType.create({"name": "Original Write Type"})
        other = self.ResumeLineType.create({"name": "Other Write Type"})
        with self.assertRaises(UserError):
            other.write({"name": "  original write type  "})

    def test_write_same_record_keeps_name_ok(self):
        rec = self.ResumeLineType.create({"name": "Self Update Type"})
        rec.write({"name": "Self Update Type"})
        self.assertEqual(rec.name, "Self Update Type")
