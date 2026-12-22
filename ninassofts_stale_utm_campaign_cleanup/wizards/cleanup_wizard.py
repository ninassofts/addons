import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StaleUtmCampaignCleanupWizard(models.TransientModel):
    _name = 'ninassofts.stale.utm.campaign.cleanup.wizard'
    _description = 'Stale UTM Campaign Cleanup Wizard'

    line_ids = fields.One2many(
        comodel_name='ninassofts.stale.utm.campaign.cleanup.wizard.line',
        inverse_name='wizard_id',
        string='Scan Results',
    )
    scanned_count = fields.Integer(string='Campaigns Scanned', readonly=True)
    stale_count = fields.Integer(string='Stale Campaigns', readonly=True)
    scan_done = fields.Boolean(string='Scan Done', readonly=True)
    csv_file = fields.Binary(string='CSV File', readonly=True)
    csv_filename = fields.Char(string='CSV Filename', readonly=True)

    def _get_campaign_reference_fields(self):
        """Return stored Many2one fields referencing utm.campaign.

        Defensive registry scan: inspects all loaded models and keeps only
        stored Many2one fields whose comodel is utm.campaign. Own transient
        models are excluded to avoid self-references.
        """
        self.ensure_one()
        ref_fields = []
        seen = set()
        for model_name, model_cls in self.env.registry.items():
            if not model_name or model_name.startswith('ninassofts.stale.utm.campaign.cleanup.'):
                continue
            if getattr(model_cls, '_transient', False) or getattr(model_cls, '_abstract', False):
                continue
            if model_name not in self.env:
                continue
            try:
                model = self.env[model_name]
                fields_map = model._fields
            except Exception:
                continue
            for field_name, field in fields_map.items():
                if not getattr(field, 'store', False):
                    continue
                if getattr(field, 'type', None) != 'many2one':
                    continue
                if getattr(field, 'comodel_name', None) != 'utm.campaign':
                    continue
                key = (model_name, field_name)
                if key in seen:
                    continue
                seen.add(key)
                ref_fields.append(key)
        return ref_fields

    def _count_campaign_references(self, campaign, ref_fields):
        """Count linked records for a campaign across discovered reference fields."""
        self.ensure_one()
        total = 0
        details = []
        for model_name, field_name in ref_fields:
            try:
                model = self.env[model_name]
                if field_name not in model._fields:
                    continue
                count = model.sudo().search_count([(field_name, '=', campaign.id)])
            except Exception as exc:
                _logger.warning(
                    'Stale UTM campaign scan: failed checking %s.%s for campaign %s: %s',
                    model_name,
                    field_name,
                    campaign.id,
                    exc,
                )
                continue
            if count:
                total += count
                details.append('%s.%s=%s' % (model_name, field_name, count))
        return total, details

    def _get_campaigns_to_scan(self):
        """Return utm.campaign recordset, defensively handling missing active field."""
        self.ensure_one()
        Campaign = self.env['utm.campaign']
        if 'active' in Campaign._fields:
            return Campaign.with_context(active_test=False).search([], order='id')
        return Campaign.search([], order='id')

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()
        ref_fields = self._get_campaign_reference_fields()
        campaigns = self._get_campaigns_to_scan()
        lines_commands = [fields.Command.clear()]
        stale_count = 0
        has_active = 'active' in self.env['utm.campaign']._fields

        for campaign in campaigns:
            ref_count, ref_details = self._count_campaign_references(campaign, ref_fields)
            is_stale = ref_count == 0
            if is_stale:
                stale_count += 1
            lines_commands.append(fields.Command.create({
                'campaign_id': campaign.id,
                'campaign_name': campaign.display_name or campaign.name or ('#%s' % campaign.id),
                'campaign_active': bool(campaign.active) if has_active and 'active' in campaign._fields else False,
                'has_active_field': has_active,
                'ref_count': ref_count,
                'ref_details': ', '.join(ref_details) if ref_details else '',
                'is_stale': is_stale,
                'selected': is_stale,
                'status': 'stale' if is_stale else 'used',
                'action_result': '',
            }))

        self.write({
            'line_ids': lines_commands,
            'scanned_count': len(campaigns),
            'stale_count': stale_count,
            'scan_done': True,
            'csv_file': False,
            'csv_filename': False,
        })
        return self._action_open_wizard()

    def _action_open_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Stale UTM Campaign Cleanup'),
            'res_model': self._name,
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': dict(self.env.context),
        }

    def _check_admin_access(self):
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')):
            raise UserError(_('Only system administrators can run stale UTM campaign cleanup.'))

    def action_cleanup(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scan_done:
            raise UserError(_('Please run a scan before cleaning up.'))

        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_('Please select at least one campaign line to clean up.'))

        log_vals = []
        ref_fields = self._get_campaign_reference_fields()
        has_active = 'active' in self.env['utm.campaign']._fields
        now = fields.Datetime.now()

        for line in selected_lines:
            campaign = line.campaign_id.exists()
            if not campaign:
                line.write({
                    'status': 'error',
                    'action_result': _('Campaign no longer exists.'),
                    'selected': False,
                })
                log_vals.append({
                    'campaign_name': line.campaign_name,
                    'campaign_id_original': line.campaign_id_res_id or 0,
                    'action_taken': 'skipped',
                    'reason': _('Campaign no longer exists.'),
                    'details': _('The campaign was not found during cleanup.'),
                    'user_id': self.env.user.id,
                    'run_at': now,
                })
                continue

            ref_count, ref_details = self._count_campaign_references(campaign, ref_fields)
            if ref_count > 0:
                reason = _('Campaign has linked records (%s).') % (', '.join(ref_details))
                line.write({
                    'ref_count': ref_count,
                    'ref_details': ', '.join(ref_details),
                    'is_stale': False,
                    'status': 'used',
                    'selected': False,
                    'action_result': reason,
                })
                log_vals.append({
                    'campaign_name': campaign.display_name or campaign.name or ('#%s' % campaign.id),
                    'campaign_id_original': campaign.id,
                    'action_taken': 'skipped',
                    'reason': reason,
                    'details': reason,
                    'user_id': self.env.user.id,
                    'run_at': now,
                })
                continue

            campaign_name = campaign.display_name or campaign.name or ('#%s' % campaign.id)
            campaign_id_original = campaign.id
            try:
                if has_active and 'active' in campaign._fields:
                    campaign.write({'active': False})
                    action_taken = 'archived'
                    reason = _('Archived stale campaign (no linked records).')
                else:
                    # Server-side recheck immediately before unlink
                    ref_count_before_unlink, ref_details_before_unlink = self._count_campaign_references(campaign, ref_fields)
                    if ref_count_before_unlink > 0:
                        reason = _('Campaign gained linked records before deletion (%s).') % (', '.join(ref_details_before_unlink))
                        line.write({
                            'ref_count': ref_count_before_unlink,
                            'ref_details': ', '.join(ref_details_before_unlink),
                            'is_stale': False,
                            'status': 'used',
                            'selected': False,
                            'action_result': reason,
                        })
                        log_vals.append({
                            'campaign_name': campaign_name,
                            'campaign_id_original': campaign_id_original,
                            'action_taken': 'skipped',
                            'reason': reason,
                            'details': reason,
                            'user_id': self.env.user.id,
                            'run_at': now,
                        })
                        continue
                    campaign.unlink()
                    action_taken = 'deleted'
                    reason = _('Deleted stale campaign (no active field, no linked records).')

                line.write({
                    'status': 'cleaned',
                    'selected': False,
                    'action_result': reason,
                    'ref_count': 0,
                    'ref_details': '',
                })
                log_vals.append({
                    'campaign_name': campaign_name,
                    'campaign_id_original': campaign_id_original,
                    'action_taken': action_taken,
                    'reason': reason,
                    'details': reason,
                    'user_id': self.env.user.id,
                    'run_at': now,
                })
            except Exception as exc:
                _logger.exception('Failed to clean stale UTM campaign %s', campaign_id_original)
                line.write({
                    'status': 'error',
                    'selected': False,
                    'action_result': _('Error: %s') % str(exc),
                })
                log_vals.append({
                    'campaign_name': campaign_name,
                    'campaign_id_original': campaign_id_original,
                    'action_taken': 'error',
                    'reason': _('Cleanup failed.'),
                    'details': str(exc),
                    'user_id': self.env.user.id,
                    'run_at': now,
                })

        if log_vals:
            self.env['ninassofts.stale.utm.campaign.cleanup.log'].sudo().create(log_vals)

        # refresh counts after cleanup
        remaining_stale = self.line_ids.filtered(lambda l: l.is_stale and l.status == 'stale')
        self.write({'stale_count': len(remaining_stale)})
        return self._action_open_wizard()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scan_done:
            raise UserError(_('Please run a scan before exporting.'))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Campaign ID',
            'Campaign Name',
            'Active',
            'Reference Count',
            'Reference Details',
            'Stale',
            'Status',
            'Action Result',
        ])
        for line in self.line_ids:
            writer.writerow([
                line.campaign_id_res_id or (line.campaign_id.id if line.campaign_id else ''),
                line.campaign_name or '',
                'Yes' if line.campaign_active else 'No',
                line.ref_count,
                line.ref_details or '',
                'Yes' if line.is_stale else 'No',
                line.status or '',
                line.action_result or '',
            ])

        content = base64.b64encode(output.getvalue().encode('utf-8'))
        filename = 'stale_utm_campaign_scan_%s.csv' % fields.Date.context_today(self).strftime('%Y%m%d')
        self.write({
            'csv_file': content,
            'csv_filename': filename,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true' % (self._name, self.id),
            'target': 'self',
        }

    @api.model
    def _cron_cleanup_stale_campaigns(self):
        """Cron entry point (disabled by default).

        Scans for stale campaigns and archives/deletes them safely.
        Only processes campaigns with no linked records at execution time.
        """
        wizard = self.create({})
        wizard.action_scan()
        stale_lines = wizard.line_ids.filtered(lambda l: l.is_stale and l.status == 'stale')
        if stale_lines:
            stale_lines.write({'selected': True})
            wizard.action_cleanup()
        _logger.info(
            'Stale UTM campaign cron finished: scanned=%s stale=%s',
            wizard.scanned_count,
            wizard.stale_count,
        )
        return True


class StaleUtmCampaignCleanupWizardLine(models.TransientModel):
    _name = 'ninassofts.stale.utm.campaign.cleanup.wizard.line'
    _description = 'Stale UTM Campaign Cleanup Wizard Line'
    _order = 'is_stale desc, ref_count asc, campaign_name asc, id asc'

    wizard_id = fields.Many2one(
        comodel_name='ninassofts.stale.utm.campaign.cleanup.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
        index=True,
    )
    campaign_id = fields.Many2one(
        comodel_name='utm.campaign',
        string='Campaign',
        required=False,
        ondelete='set null',
        readonly=True,
    )
    campaign_id_res_id = fields.Integer(string='Campaign ID', readonly=True)
    campaign_name = fields.Char(string='Campaign Name', readonly=True)
    campaign_active = fields.Boolean(string='Active', readonly=True)
    has_active_field = fields.Boolean(string='Has Active Field', readonly=True)
    ref_count = fields.Integer(string='Reference Count', readonly=True)
    ref_details = fields.Text(string='Reference Details', readonly=True)
    is_stale = fields.Boolean(string='Stale', readonly=True)
    selected = fields.Boolean(string='Select')
    status = fields.Selection(
        selection=[
            ('stale', 'Stale (No Links)'),
            ('used', 'Used (Has Links)'),
            ('cleaned', 'Cleaned'),
            ('skipped', 'Skipped'),
            ('error', 'Error'),
        ],
        string='Status',
        readonly=True,
        default='stale',
    )
    action_result = fields.Char(string='Result', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('campaign_id') and not vals.get('campaign_id_res_id'):
                vals['campaign_id_res_id'] = vals['campaign_id']
        return super().create(vals_list)
