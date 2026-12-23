from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    sale_block_zero_price = fields.Boolean(
        string="Block Zero Price on Confirmation",
        default=False,
    )
