from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    sale_block_negative_qty = fields.Boolean(
        related="company_id.sale_block_negative_qty",
        readonly=False,
        string="Block Negative Quantities on Sales Orders",
    )
