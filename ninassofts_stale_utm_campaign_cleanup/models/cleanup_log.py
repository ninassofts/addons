from odoo import fields, models


class StaleUtmCampaignCleanupLog(models.Model):
    _name = 'ninassofts.stale.utm.campaign.cleanup.log'
    _description = 'Stale UTM Campaign Cleanup Log'
    _order = 'create_date desc, id desc'
    _rec_name = 'campaign_name'

    campaign_name = fields.Char(string='Campaign Name', required=True, readonly=True)
    campaign_id_original = fields.Integer(string='Original Campaign ID', readonly=True)
    action_taken = fields.Selection(
        selection=[
            ('archived', 'Archived'),
            ('deleted', 'Deleted'),
            ('skipped', 'Skipped'),
            ('error', 'Error'),
        ],
        string='Action',
        required=True,
        readonly=True,
        index=True,
    )
    reason = fields.Char(string='Reason', readonly=True)
    details = fields.Text(string='Details', readonly=True)
    user_id = fields.Many2one(
        comodel_name='res.users',
        string='Executed By',
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
        ondelete='restrict',
        index=True,
    )
    run_at = fields.Datetime(
        string='Run At',
        default=fields.Datetime.now,
        required=True,
        readonly=True,
        index=True,
    )
