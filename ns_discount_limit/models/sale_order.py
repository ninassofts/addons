from odoo import _, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        for order in self:
            order._ns_check_discount_limit()
        return super().action_confirm()

    def _ns_check_discount_limit(self):
        """Block confirmation when a line discount exceeds the configured company limit.

        The check is intentionally performed server-side at confirmation time to
        remain robust regardless of UI changes. Section/note lines are ignored.
        """
        self.ensure_one()
        company = self.company_id
        if not company.sale_discount_limit_enabled:
            return

        limit = company.sale_discount_limit_percent
        if (
            company.sale_discount_limit_manager_exempt
            and self.env.user.has_group("sales_team.group_sale_manager")
        ):
            return

        for line in self.order_line.filtered(lambda l: not l.display_type):
            # Discount is a percentage (0-100). Only block when strictly above limit.
            if (line.discount or 0.0) > limit:
                line_name = line.display_name or line.name or line.product_id.display_name or _("(no description)")
                raise UserError(
                    _(
                        "You cannot confirm this quotation because a discount exceeds "
                        "the allowed limit.\n\n"
                        "Order: %(order)s\n"
                        "Line: %(line)s\n"
                        "Discount: %(discount).2f%%\n"
                        "Allowed maximum: %(limit).2f%%",
                        order=order.display_name,
                        line=line_name,
                        discount=line.discount,
                        limit=limit,
                    )
                )
