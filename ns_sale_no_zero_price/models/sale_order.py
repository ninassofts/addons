from odoo import _, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        for order in self:
            order._ns_check_zero_price_lines()
        return super().action_confirm()

    def _ns_check_zero_price_lines(self):
        """Block confirmation when a product line has a zero or negative unit price.

        The check is intentionally performed server-side at confirmation time so it
        cannot be bypassed from the UI. Section/note lines (display_type set) are
        ignored. The company-dependent setting `sale_block_zero_price` controls
        whether the check is active.
        """
        self.ensure_one()
        company = self.company_id
        if not company or not company.sale_block_zero_price:
            return

        bad_lines = self.order_line.filtered(
            lambda line: not line.display_type and (line.price_unit or 0.0) <= 0.0
        )
        if not bad_lines:
            return

        line_details = []
        for line in bad_lines:
            line_name = (
                line.display_name
                or line.name
                or (line.product_id.display_name if line.product_id else False)
                or _("(no description)")
            )
            line_details.append(
                _(
                    "- %(line)s (unit price: %(price).2f)",
                    line=line_name,
                    price=line.price_unit or 0.0,
                )
            )

        raise UserError(
            _(
                "You cannot confirm this quotation because it contains product line(s) "
                "with a zero or negative unit price.\n\n"
                "Order: %(order)s\n"
                "Offending line(s):\n%(lines)s\n\n"
                "Please set a positive unit price on each line, or disable the "
                '"Block zero price on confirmation" setting in Sales settings.',
                order=order.display_name,
                lines="\n".join(line_details),
            )
        )
