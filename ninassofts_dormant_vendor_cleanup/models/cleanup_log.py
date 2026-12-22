from odoo import fields, models


class DormantVendorCleanupLog(models.Model):
    _name = "ninassofts.dormant.vendor.cleanup.log"
    _description = "Dormant Vendor Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "partner_name"

    partner_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        ondelete="set null",
        readonly=True,
        index=True,
    )
    partner_name = fields.Char(string="Vendor Name", required=True, readonly=True)
    commercial_partner_id = fields.Many2one(
        "res.partner",
        string="Commercial Entity",
        ondelete="set null",
        readonly=True,
    )
    country_id = fields.Many2one("res.country", string="Country", readonly=True)
    last_confirmed_po_date = fields.Datetime(string="Last Confirmed PO Date", readonly=True)
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    archived_by_id = fields.Many2one(
        "res.users",
        string="Archived By",
        readonly=True,
        default=lambda self: self.env.user,
    )
    archived_date = fields.Datetime(
        string="Archived Date",
        readonly=True,
        default=fields.Datetime.now,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        default=lambda self: self.env.company,
        index=True,
    )
    note = fields.Char(string="Note", readonly=True)
