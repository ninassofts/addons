from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    purchase_approval_enabled = fields.Boolean(
        string="Purchase Approval",
        default=False,
    )
    purchase_approval_amount_limit = fields.Monetary(
        string="Purchase Approval Limit",
        currency_field="currency_id",
        default=0.0,
    )
