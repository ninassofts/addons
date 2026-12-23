from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    purchase_block_negative_qty = fields.Boolean(
        related="company_id.purchase_block_negative_qty",
        string="Block Negative Purchase Quantities",
        readonly=False,
    )
