from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sale_block_zero_price = fields.Boolean(
        related="company_id.sale_block_zero_price",
        readonly=False,
    )
