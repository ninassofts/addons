from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    purchase_block_negative_qty = fields.Boolean(
        string="Block Negative Purchase Quantities",
        help=(
            "If enabled, purchase orders cannot be confirmed when a product line "
            "has a quantity less than or equal to zero."
        ),
    )
