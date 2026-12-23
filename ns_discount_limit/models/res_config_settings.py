from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sale_discount_limit_enabled = fields.Boolean(
        related="company_id.sale_discount_limit_enabled",
        readonly=False,
    )
    sale_discount_limit_percent = fields.Float(
        related="company_id.sale_discount_limit_percent",
        readonly=False,
    )
    sale_discount_limit_manager_exempt = fields.Boolean(
        related="company_id.sale_discount_limit_manager_exempt",
        readonly=False,
    )
