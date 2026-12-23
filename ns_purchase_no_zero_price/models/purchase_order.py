from odoo import _, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def button_confirm(self):
        for order in self:
            if order.company_id.purchase_block_zero_price:
                invalid_lines = order.order_line.filtered(
                    lambda line: not line.display_type and line.price_unit <= 0
                )
                if invalid_lines:
                    lines_detail = "\n".join(
                        "- %s (unit price: %s)"
                        % (
                            line.name or line.product_id.display_name or _("Unnamed line"),
                            line.price_unit,
                        )
                        for line in invalid_lines
                    )
                    raise UserError(
                        _(
                            "Cannot confirm purchase order %(order)s because the following "
                            "product line(s) have a unit price equal to or below zero:\n"
                            "%(lines)s\n\n"
                            "Please set a valid unit price on each line, or disable "
                            "\"Block Purchase Confirmation on Zero Price\" in Purchase settings.",
                            order=order.display_name or order.name or _("New"),
                            lines=lines_detail,
                        )
                    )
        return super().button_confirm()
