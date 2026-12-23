from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    sale_approval_enabled = fields.Boolean(
        string="Sale Approval Enabled",
        default=False,
    )
    sale_approval_amount_limit = fields.Monetary(
        string="Sale Approval Amount Limit",
        currency_field="currency_id",
        default=0.0,
        help="Sales orders with a total amount greater than or equal to this limit require manager approval before confirmation.",
    )
