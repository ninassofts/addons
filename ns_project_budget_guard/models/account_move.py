from odoo import _, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_post(self):
        for move in self:
            if move.state != "posted" and move.move_type in ("in_invoice", "in_refund"):
                move._ns_check_budget_overrun_before_post()
        return super().action_post()

    def _ns_check_budget_overrun_before_post(self):
        self.ensure_one()
        budgets = self._ns_get_impacted_active_budgets()
        for budget in budgets:
            extra_actual = self._ns_get_actual_delta_for_budget(budget)
            extra_committed = -self._ns_get_committed_reduction_for_budget(budget)
            if not extra_actual and not extra_committed:
                continue
            budget._check_overrun_for_amount(
                operation_label=_("Vendor Bill %s", self.name or self.ref or self.display_name),
                operation_amount=extra_actual,
                extra_committed=extra_committed,
                extra_actual_purchase=extra_actual,
            )

    def _ns_get_impacted_active_budgets(self):
        self.ensure_one()
        account_ids = set()
        lines = self.invoice_line_ids.filtered(lambda l: not l.display_type and l.analytic_distribution)
        for line in lines:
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

    def _ns_get_actual_delta_for_budget(self, budget):
        self.ensure_one()
        total = 0.0
        for line in self.invoice_line_ids.filtered(lambda l: not l.display_type and l.analytic_distribution):
            percent = budget._get_analytic_percent(line.analytic_distribution)
            if not percent:
                continue
            # Use balance when available (company currency, signed). For draft moves,
            # balance may be computed; fall back to signed price_subtotal converted.
            balance = line.balance
            if not balance and line.price_subtotal:
                sign = -1.0 if self.move_type == "in_refund" else 1.0
                company_currency = self.company_id.currency_id
                line_currency = line.currency_id or company_currency
                date = self.invoice_date or self.date or fields.Date.context_today(line)
                balance = line_currency._convert(
                    line.price_subtotal * sign,
                    company_currency,
                    self.company_id,
                    date,
                    round=False,
                )
            total += (balance or 0.0) * (percent / 100.0)
        return total

    def _ns_get_committed_reduction_for_budget(self, budget):
        """Estimate committed reduction caused by posting this bill.

        When a vendor bill is linked to a confirmed PO line, posting it increases
        qty_invoiced and therefore reduces committed (remaining-to-invoice).
        We subtract this reduction from the projected impact to avoid double counting.
        """
        self.ensure_one()
        total = 0.0
        company_currency = self.company_id.currency_id
        for line in self.invoice_line_ids.filtered(lambda l: not l.display_type and l.analytic_distribution):
            purchase_line = getattr(line, "purchase_line_id", False)
            if not purchase_line or purchase_line.order_id.state not in ("purchase", "done"):
                continue
            percent = budget._get_analytic_percent(line.analytic_distribution)
            if not percent:
                continue
            qty = purchase_line.product_qty or 0.0
            if qty <= 0.0:
                continue
            # Quantity invoiced by this draft move is not yet included in purchase_line.qty_invoiced.
            billed_qty = line.quantity or 0.0
            if self.move_type == "in_refund":
                billed_qty = -billed_qty
            remaining_qty_before = max(qty - (purchase_line.qty_invoiced or 0.0), 0.0)
            reduction_qty = max(min(billed_qty, remaining_qty_before), 0.0)
            if not reduction_qty:
                continue
            base = (reduction_qty / qty) * (purchase_line.price_subtotal or 0.0)
            amount = base * (percent / 100.0)
            order_currency = purchase_line.currency_id or company_currency
            date = purchase_line.order_id.date_approve or purchase_line.order_id.date_order or self.invoice_date
            total += order_currency._convert(amount, company_currency, self.company_id, date, round=False)
        return total
