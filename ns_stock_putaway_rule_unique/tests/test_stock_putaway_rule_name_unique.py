from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPutawayRuleNameUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Rule = cls.env["stock.putaway.rule"]
        cls.Location = cls.env["stock.location"]
        cls.loc_in_1 = cls.Location.create(
            {"name": "NST Input A", "usage": "internal"}
        )
        cls.loc_out_1 = cls.Location.create(
            {
                "name": "NST Shelf A1",
                "usage": "internal",
                "location_id": cls.loc_in_1.id,
            }
        )
        cls.loc_in_2 = cls.Location.create(
            {"name": "NST Input B", "usage": "internal"}
        )
        cls.loc_out_2 = cls.Location.create(
            {
                "name": "NST Shelf B1",
                "usage": "internal",
                "location_id": cls.loc_in_2.id,
            }
        )

    def _create_rule(self, location_in, location_out, name=False):
        return self.Rule.create(
            {
                "name": name,
                "location_in_id": location_in.id,
                "location_out_id": location_out.id,
            }
        )

    def test_create_named_rule_ok(self):
        rule = self._create_rule(self.loc_in_1, self.loc_out_1, "NST Fast Lane")
        self.assertTrue(rule.id)
        self.assertEqual(rule.name, "NST Fast Lane")

    def test_create_duplicate_name_same_location_blocked(self):
        self._create_rule(self.loc_in_1, self.loc_out_1, "NST Dup Lane")
        with self.assertRaises(UserError):
            self._create_rule(self.loc_in_1, self.loc_out_1, "NST Dup Lane")

    def test_create_duplicate_name_case_insensitive_trimmed_blocked(self):
        self._create_rule(self.loc_in_1, self.loc_out_1, "NST Case Lane")
        with self.assertRaises(UserError):
            self._create_rule(self.loc_in_1, self.loc_out_1, "  nst case lane  ")

    def test_same_name_other_location_allowed(self):
        self._create_rule(self.loc_in_1, self.loc_out_1, "NST Shared Lane")
        rule_2 = self._create_rule(self.loc_in_2, self.loc_out_2, "nst shared lane")
        self.assertTrue(rule_2.id)

    def test_empty_names_same_location_allowed(self):
        rule_1 = self._create_rule(self.loc_in_1, self.loc_out_1)
        rule_2 = self._create_rule(self.loc_in_1, self.loc_out_1)
        self.assertTrue(rule_1.id and rule_2.id)

    def test_whitespace_only_name_ignored(self):
        rule_1 = self._create_rule(self.loc_in_1, self.loc_out_1, "   ")
        rule_2 = self._create_rule(self.loc_in_1, self.loc_out_1, "NST Real Name")
        self.assertTrue(rule_1.id and rule_2.id)

    def test_write_duplicate_name_blocked(self):
        self._create_rule(self.loc_in_1, self.loc_out_1, "NST Write Lane")
        rule_2 = self._create_rule(self.loc_in_1, self.loc_out_1, "NST Other Lane")
        with self.assertRaises(UserError):
            rule_2.write({"name": "nst write lane "})

    def test_write_unique_name_ok(self):
        rule_1 = self._create_rule(self.loc_in_1, self.loc_out_1, "NST Old Lane")
        rule_1.write({"name": "NST Renamed Lane"})
        self.assertEqual(rule_1.name, "NST Renamed Lane")

    def test_in_batch_duplicate_blocked(self):
        with self.assertRaises(UserError):
            self.Rule.create(
                [
                    {
                        "name": "NST Batch Lane",
                        "location_in_id": self.loc_in_1.id,
                        "location_out_id": self.loc_out_1.id,
                    },
                    {
                        "name": "nst batch lane",
                        "location_in_id": self.loc_in_1.id,
                        "location_out_id": self.loc_out_1.id,
                    },
                ]
            )

    def test_duplicate_against_archived_rule_blocked(self):
        rule_1 = self._create_rule(self.loc_in_1, self.loc_out_1, "NST Ghost Lane")
        rule_1.active = False
        with self.assertRaises(UserError):
            self._create_rule(self.loc_in_1, self.loc_out_1, "nst ghost lane")
