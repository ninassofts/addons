from odoo import _, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def button_confirm(self):
        for order in self:
            if order.state in ("draft", "sent"):
                order._ns_check_budget_overrun_before_confirm()
        return super().button_confirm()

    def _ns_check_budget_overrun_before_confirm(self):
        self.ensure_one()
        budgets = self._ns_get_impacted_active_budgets()
        for budget in budgets:
            extra_committed = self._ns_get_committed_delta_for_budget(budget)
            if not extra_committed:
                continue
            budget._check_overrun_for_amount(
                operation_label=_("Purchase Order %s", self.name or self.display_name),
                operation_amount=extra_committed,
                extra_committed=extra_committed,
            )

    def _ns_get_impacted_active_budgets(self):
        self.ensure_one()
        account_ids = set()
        for line in self.order_line.filtered(lambda l: not l.display_type and l.analytic_distribution):
            for key in line.analytic_distribution.keys():
                for part in str(key).split(","):
                    part = part.strip()
                    if part.isdigit():
                        account_ids.add(int(part))
        if not account_ids:
            return self.env["ns.project.budget"]
        return self.env["ns.project.budget"].sudo().search([
            ("state", "=", "active"),
            ("active", "=", True),
            ("company_id", "=", self.company_id.id),
            ("analytic_account_id", "in", list(account_ids)),
        ])

    def _ns_get_committed_delta_for_budget(self, budget):
        self.ensure_one()
        total = 0.0
        company_currency = budget.company_id.currency_id
        for line in self.order_line.filtered(lambda l: not l.display_type and l.analytic_distribution):
            percent = budget._get_analytic_percent(line.analytic_distribution)
            if not percent:
                continue
            qty = line.product_qty or 0.0
            if qty <= 0.0:
                continue
            remaining_qty = max(qty - (line.qty_invoiced or 0.0), 0.0)
            if remaining_qty <= 0.0:
                continue
            base = (remaining_qty / qty) * (line.price_subtotal or 0.0)
            amount = base * (percent / 100.0)
            order_currency = line.currency_id or company_currency
            date = line.order_id.date_approve or line.order_id.date_order or line.date_order or self.date_order
            total += order_currency._convert(amount, company_currency, self.company_id, date, round=False)
        return total
