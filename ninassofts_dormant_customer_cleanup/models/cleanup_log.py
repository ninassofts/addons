from odoo import api, fields, models


class DormantCustomerCleanupLog(models.Model):
    _name = "ninassofts.dormant.customer.cleanup.log"
    _description = "Dormant Customer Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default="New",
        copy=False,
        readonly=True,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    cutoff_date = fields.Datetime(string="Cutoff Date", readonly=True)
    salesperson_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson Filter",
        readonly=True,
        ondelete="set null",
    )
    country_id = fields.Many2one(
        comodel_name="res.country",
        string="Country Filter",
        readonly=True,
        ondelete="set null",
    )
    exclude_user_partners = fields.Boolean(
        string="Excluded User-Linked Partners",
        readonly=True,
    )
    exclude_open_quotations = fields.Boolean(
        string="Excluded Open Quotations",
        readonly=True,
    )
    preview_count = fields.Integer(string="Previewed Partners", readonly=True)
    archived_count = fields.Integer(string="Archived Partners", readonly=True)
    partner_ids = fields.Many2many(
        comodel_name="res.partner",
        relation="ninassofts_dormant_cleanup_log_partner_rel",
        column1="log_id",
        column2="partner_id",
        string="Archived Partners",
        readonly=True,
    )
    note = fields.Text(string="Notes", readonly=True)

    @api.model
    def _cron_dormant_customer_cleanup(self):
        """Placeholder cron hook (disabled by default).

        V1 keeps automatic archiving disabled. This hook exists so operators can
        enable and extend it in a controlled way after validating the dry-run.
        """
        return True
