from odoo import _, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def button_confirm(self):
        for order in self:
            if order.state not in ("draft", "sent"):
                continue
            if not order.company_id.purchase_block_negative_qty:
                continue
            invalid_lines = order.order_line.filtered(
                lambda line: not line.display_type and line.product_qty <= 0
            )
            if invalid_lines:
                lines_detail = "\n".join(
                    "- %s (qty: %s)"
                    % (
                        line.display_name or line.name or line.product_id.display_name or _("Unnamed line"),
                        line.product_qty,
                    )
                    for line in invalid_lines
                )
                raise UserError(
                    _(
                        "You cannot confirm purchase order %(order)s because the following "
                        "product line(s) have a quantity less than or equal to zero:\n%(lines)s",
                        order=order.display_name,
                        lines=lines_detail,
                    )
                )
        return super().button_confirm()
