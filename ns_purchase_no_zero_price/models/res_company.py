from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    purchase_block_zero_price = fields.Boolean(
        string="Block Purchase Confirmation on Zero Price",
        help="If enabled, purchase orders cannot be confirmed when a product line has a unit price equal to or below zero.",
        default=False,
    )
