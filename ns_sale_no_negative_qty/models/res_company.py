from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    sale_block_negative_qty = fields.Boolean(
        string="Block Negative Quantities on Sales Orders",
        default=False,
        help=(
            "If enabled, sales order confirmation is blocked when a product line "
            "has a quantity less than or equal to zero."
        ),
    )
