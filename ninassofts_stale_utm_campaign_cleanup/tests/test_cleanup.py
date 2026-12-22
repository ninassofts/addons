import base64
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestStaleUtmCampaignCleanup(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Campaign = cls.env['utm.campaign']
        cls.Wizard = cls.env['ninassofts.stale.utm.campaign.cleanup.wizard']
        cls.Log = cls.env['ninassofts.stale.utm.campaign.cleanup.log']
        cls.campaign_unused = cls.Campaign.create({'name': 'NS Test Unused Campaign'})
        cls.campaign_used = cls.Campaign.create({'name': 'NS Test Used Campaign'})

    def _get_line(self, wizard, campaign):
        return wizard.line_ids.filtered(lambda l: l.campaign_id.id == campaign.id)

    def test_scan_detects_unused_campaign(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()

        unused_line = self._get_line(wizard, self.campaign_unused)
        self.assertTrue(unused_line, 'Unused campaign should appear in scan results.')
        self.assertTrue(unused_line.is_stale)
        self.assertEqual(unused_line.status, 'stale')
        self.assertEqual(unused_line.ref_count, 0)
        self.assertTrue(unused_line.selected)

    def test_scan_excludes_used_campaign(self):
        wizard = self.Wizard.create({})

        original_count_refs = wizard._count_campaign_references

        def fake_count_refs(campaign, ref_fields):
            if campaign.id == self.campaign_used.id:
                return 2, ['res.partner.campaign_id=2']
            return original_count_refs(campaign, ref_fields)

        with patch.object(type(wizard), '_count_campaign_references', side_effect=lambda self_w, campaign, ref_fields: fake_count_refs(campaign, ref_fields)):
            wizard.action_scan()

        used_line = self._get_line(wizard, self.campaign_used)
        self.assertTrue(used_line, 'Used campaign should appear in scan results.')
        self.assertFalse(used_line.is_stale)
        self.assertEqual(used_line.status, 'used')
        self.assertEqual(used_line.ref_count, 2)
        self.assertFalse(used_line.selected)
        self.assertIn('res.partner.campaign_id=2', used_line.ref_details)

    def test_cleanup_archives_or_deletes_unused_campaign_safely(self):
        campaign = self.Campaign.create({'name': 'NS Test Cleanup Target'})
        wizard = self.Wizard.create({})
        wizard.action_scan()

        line = self._get_line(wizard, campaign)
        self.assertTrue(line.is_stale)
        line.selected = True

        wizard.action_cleanup()

        # Campaign should be archived if active exists, else deleted.
        campaign_exists = self.Campaign.with_context(active_test=False).browse(campaign.id).exists()
        if 'active' in self.Campaign._fields:
            self.assertTrue(campaign_exists, 'Campaign should still exist when active field is available.')
            self.assertFalse(campaign_exists.active, 'Stale campaign should be archived.')
            expected_action = 'archived'
        else:
            self.assertFalse(campaign_exists, 'Campaign should be deleted when no active field exists.')
            expected_action = 'deleted'

        line = self._get_line(wizard, campaign)
        self.assertEqual(line.status, 'cleaned')
        self.assertFalse(line.selected)
        self.assertTrue(line.action_result)

        log = self.Log.search([('campaign_id_original', '=', campaign.id)], limit=1, order='id desc')
        self.assertTrue(log, 'Cleanup log should be created.')
        self.assertEqual(log.action_taken, expected_action)
        self.assertEqual(log.user_id, self.env.user)

    def test_cleanup_rechecks_before_action(self):
        campaign = self.Campaign.create({'name': 'NS Test Recheck Target'})
        wizard = self.Wizard.create({})
        wizard.action_scan()
        line = self._get_line(wizard, campaign)
        self.assertTrue(line.is_stale)
        line.selected = True

        original_count_refs = wizard._count_campaign_references

        def fake_count_refs(campaign_rec, ref_fields):
            if campaign_rec.id == campaign.id:
                return 1, ['mailing.mailing.campaign_id=1']
            return original_count_refs(campaign_rec, ref_fields)

        with patch.object(type(wizard), '_count_campaign_references', side_effect=lambda self_w, campaign_rec, ref_fields: fake_count_refs(campaign_rec, ref_fields)):
            wizard.action_cleanup()

        campaign_exists = self.Campaign.with_context(active_test=False).browse(campaign.id).exists()
        self.assertTrue(campaign_exists, 'Used campaign must not be archived/deleted.')
        if 'active' in self.Campaign._fields:
            self.assertTrue(campaign_exists.active)

        line = self._get_line(wizard, campaign)
        self.assertEqual(line.status, 'used')
        self.assertFalse(line.is_stale)
        self.assertFalse(line.selected)
        self.assertIn('linked records', line.action_result.lower())

        log = self.Log.search([('campaign_id_original', '=', campaign.id)], limit=1, order='id desc')
        self.assertTrue(log)
        self.assertEqual(log.action_taken, 'skipped')

    def test_export_csv(self):
        wizard = self.Wizard.create({})
        wizard.action_scan()
        action = wizard.action_export_csv()
        self.assertEqual(action.get('type'), 'ir.actions.act_url')
        self.assertTrue(wizard.csv_file)
        self.assertTrue(wizard.csv_filename.endswith('.csv'))
        content = base64.b64decode(wizard.csv_file).decode('utf-8')
        self.assertIn('Campaign Name', content)
        self.assertIn('NS Test Unused Campaign', content)

    def test_scan_required_before_cleanup(self):
        wizard = self.Wizard.create({})
        with self.assertRaises(UserError):
            wizard.action_cleanup()
