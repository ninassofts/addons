from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    purchase_block_zero_price = fields.Boolean(
        related="company_id.purchase_block_zero_price",
        readonly=False,
        string="Block Purchase Confirmation on Zero Price",
    )
