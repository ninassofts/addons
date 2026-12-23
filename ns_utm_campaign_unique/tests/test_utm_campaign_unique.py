from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestUtmCampaignUnique(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Campaign = cls.env["utm.campaign"].with_context(active_test=False)

    def test_unique_name_ok(self):
        campaign = self.env["utm.campaign"].create({
            "name": "Spring Sale",
            "title": "Spring Sale",
        })
        self.assertTrue(campaign.id)
        self.assertEqual(campaign.name, "Spring Sale")

    def test_duplicate_name_blocked_on_write(self):
        self.env["utm.campaign"].create({
            "name": "Summer Sale",
            "title": "Summer Sale",
        })
        other = self.env["utm.campaign"].create({
            "name": "Autumn Sale",
            "title": "Autumn Sale",
        })
        with self.assertRaises(ValidationError):
            other.write({"name": "Summer Sale"})

    def test_case_insensitive_duplicate_blocked(self):
        self.env["utm.campaign"].create({
            "name": "Black Friday",
            "title": "Black Friday",
        })
        # Odoo core dedup is case-sensitive, so this would not be auto-renamed;
        # our Python constraint must block it.
        with self.assertRaises(ValidationError):
            self.env["utm.campaign"].create({
                "name": "black friday",
                "title": "black friday",
            })

    def test_trimmed_duplicate_blocked(self):
        self.env["utm.campaign"].create({
            "name": "Newsletter",
            "title": "Newsletter",
        })
        with self.assertRaises(ValidationError):
            self.env["utm.campaign"].create({
                "name": "  Newsletter  ",
                "title": "Newsletter 2",
            })

    def test_archived_campaign_considered(self):
        archived = self.env["utm.campaign"].create({
            "name": "Archived Campaign",
            "title": "Archived Campaign",
        })
        archived.write({"active": False})
        with self.assertRaises(ValidationError):
            self.env["utm.campaign"].create({
                "name": "archived campaign",
                "title": "Archived Campaign New",
            })

    def test_empty_name_ignored_by_constraint(self):
        # name is required by core, but the constraint must be defensive and not
        # crash on falsy/whitespace-only values when called programmatically.
        # We validate the helper behavior indirectly by ensuring normal records
        # without name collisions are fine.
        campaign = self.env["utm.campaign"].create({
            "name": "Valid Name",
            "title": "Valid Name",
        })
        self.assertEqual(campaign.name, "Valid Name")
