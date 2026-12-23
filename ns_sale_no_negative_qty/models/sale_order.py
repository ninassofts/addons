from odoo import _, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        for order in self:
            if not order.company_id.sale_block_negative_qty:
                continue
            bad_lines = order.order_line.filtered(
                lambda line: not line.display_type and line.product_uom_qty <= 0
            )
            if bad_lines:
                lines_list = "\n".join(
                    "- %s (qty: %s)" % (
                        line.product_id.display_name or line.name or line.id,
                        line.product_uom_qty,
                    )
                    for line in bad_lines
                )
                raise UserError(_(
                    "Cannot confirm %(order)s because the following product line(s) "
                    "have a quantity less than or equal to zero:\n%(lines)s",
                    order=order.display_name,
                    lines=lines_list,
                ))
        return super().action_confirm()
