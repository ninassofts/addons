from odoo import _, api, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def copy(self, default=None):
        default = dict(default or {})
        # Avoid copying a customer reference that must remain unique per customer.
        default.setdefault("client_order_ref", False)
        return super().copy(default=default)

    @api.constrains("client_order_ref", "partner_id", "company_id", "state")
    def _check_unique_client_order_ref(self):
        for order in self:
            ref = (order.client_order_ref or "").strip()
            if not ref:
                continue
            # Cancelled orders are ignored defensively: they must not block active orders,
            # and cancelling an order must not be blocked by this check.
            if order.state == "cancel":
                continue
            commercial_partner = order.partner_id.commercial_partner_id
            if not commercial_partner:
                continue

            domain = [
                ("id", "!=", order.id),
                ("partner_id.commercial_partner_id", "=", commercial_partner.id),
                ("state", "!=", "cancel"),
                ("client_order_ref", "!=", False),
            ]
            if order.company_id:
                domain.append(("company_id", "=", order.company_id.id))

            candidates = self.search(domain)
            duplicates = candidates.filtered(
                lambda candidate, current_ref=ref: (candidate.client_order_ref or "").strip() == current_ref
            )
            if duplicates:
                duplicate = duplicates[:1]
                raise UserError(
                    _(
                        "The customer reference '%(ref)s' is already used on sales order %(order)s "
                        "for customer %(customer)s. Please use a unique customer reference.",
                        ref=ref,
                        order=duplicate.display_name,
                        customer=commercial_partner.display_name,
                    )
                )
