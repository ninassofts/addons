from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSkillTypeUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.SkillType = cls.env["hr.skill.type"]

    def test_unique_name_ok(self):
        rec = self.SkillType.create({"name": "Languages"})
        self.assertTrue(rec)

    def test_duplicate_case_trim_blocked(self):
        self.SkillType.create({"name": "Programming"})
        with self.assertRaises(UserError):
            self.SkillType.create({"name": "  programming "})

    def test_rename_to_duplicate_blocked(self):
        self.SkillType.create({"name": "Soft Skills"})
        rec = self.SkillType.create({"name": "Technical"})
        with self.assertRaises(UserError):
            rec.write({"name": "soft skills"})

    def test_archived_duplicate_blocked(self):
        rec = self.SkillType.create({"name": "Management"})
        rec.action_archive()
        with self.assertRaises(UserError):
            self.SkillType.create({"name": "Management"})
