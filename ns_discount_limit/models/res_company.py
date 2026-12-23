from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    sale_discount_limit_enabled = fields.Boolean(
        string="Enable Sale Discount Limit",
        default=False,
    )
    sale_discount_limit_percent = fields.Float(
        string="Maximum Discount (%)",
        default=0.0,
    )
    sale_discount_limit_manager_exempt = fields.Boolean(
        string="Allow Sales Managers to Exceed Limit",
        default=False,
    )
