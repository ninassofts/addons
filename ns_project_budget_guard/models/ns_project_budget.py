from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class NsProjectBudget(models.Model):
    _name = "ns.project.budget"
    _description = "Project Budget"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "project_id, id desc"

    name = fields.Char(required=True, tracking=True)
    project_id = fields.Many2one(
        "project.project",
        string="Project",
        required=True,
        index=True,
        ondelete="cascade",
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="project_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        related="company_id.currency_id",
        store=True,
        readonly=True,
    )
    analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Analytic Account",
        related="project_id.analytic_account_id",
        store=True,
        readonly=True,
        index=True,
    )
    date_start = fields.Date(string="Start Date")
    date_end = fields.Date(string="End Date")
    amount_planned_total = fields.Monetary(
        string="Planned Total",
        currency_field="currency_id",
        tracking=True,
    )
    line_ids = fields.One2many(
        "ns.project.budget.line",
        "budget_id",
        string="Budget Lines",
        copy=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("active", "Active"),
            ("closed", "Closed"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    active = fields.Boolean(default=True)
    threshold_watch = fields.Integer(string="Watch Threshold (%)", default=70)
    threshold_risk = fields.Integer(string="Risk Threshold (%)", default=90)
    threshold_block = fields.Integer(string="Block Threshold (%)", default=100)
    block_enabled = fields.Boolean(
        string="Block on Overrun",
        default=False,
        help="When enabled, confirming a purchase order or posting a vendor bill "
        "is blocked if the projected consumed amount exceeds the block threshold.",
    )
    notes = fields.Text(string="Notes")

    amount_lines_total = fields.Monetary(
        string="Lines Planned Total",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    amount_committed = fields.Monetary(
        string="Committed",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    amount_actual_purchase = fields.Monetary(
        string="Actual Purchases",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    amount_actual_timesheet = fields.Monetary(
        string="Actual Timesheets",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    amount_actual = fields.Monetary(
        string="Actual Total",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    amount_consumed = fields.Monetary(
        string="Consumed",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
        help="Committed + Actual. Committed is the remaining-to-invoice amount on confirmed purchase orders.",
    )
    amount_remaining = fields.Monetary(
        string="Remaining",
        currency_field="currency_id",
        compute="_compute_budget_amounts",
    )
    consumption_rate = fields.Float(
        string="Consumption Rate (%)",
        compute="_compute_budget_amounts",
        aggregator="avg",
    )
    status = fields.Selection(
        [
            ("under_control", "Under Control"),
            ("watch", "Watch"),
            ("risk", "At Risk"),
            ("over", "Over Budget"),
        ],
        string="Budget Status",
        compute="_compute_budget_amounts",
    )
    has_timesheet_cost_warning = fields.Boolean(
        string="Missing Timesheet Cost Warning",
        compute="_compute_budget_amounts",
    )

    _sql_constraints = [
        (
            "amount_planned_total_positive",
            "CHECK(amount_planned_total > 0)",
            "The planned total must be strictly positive.",
        ),
    ]

    @api.constrains("project_id", "state", "company_id", "active")
    def _check_single_active_budget(self):
        for budget in self:
            if not budget.active or budget.state != "active" or not budget.project_id:
                continue
            domain = [
                ("id", "!=", budget.id),
                ("project_id", "=", budget.project_id.id),
                ("state", "=", "active"),
                ("active", "=", True),
            ]
            if self.search_count(domain, limit=1):
                raise ValidationError(
                    _(
                        "Project '%(project)s' already has an active budget. "
                        "Close or archive the existing active budget before activating another one.",
                        project=budget.project_id.display_name,
                    )
                )

    @api.constrains("threshold_watch", "threshold_risk", "threshold_block")
    def _check_thresholds(self):
        for budget in self:
            values = (budget.threshold_watch, budget.threshold_risk, budget.threshold_block)
            if any(value < 1 or value > 150 for value in values):
                raise ValidationError(_("Thresholds must be integers between 1 and 150."))
            if not (budget.threshold_watch < budget.threshold_risk < budget.threshold_block):
                raise ValidationError(
                    _("Thresholds must be strictly increasing: watch < risk < block.")
                )

    def _ns_get_project_analytic_account(self, project):
        """Return the project's analytic account across Odoo versions.

        Odoo 17 uses `analytic_account_id` on project.project; Odoo 18+ uses
        `account_id`. Read whichever field exists to keep the module portable.
        """
        if not project:
            return self.env["account.analytic.account"]
        if "account_id" in project._fields:
            return project.account_id
        if "analytic_account_id" in project._fields:
            return project.analytic_account_id
        return self.env["account.analytic.account"]

    @api.constrains("project_id", "analytic_account_id")
    def _check_analytic_account(self):
        for budget in self:
            if not budget.project_id:
                continue
            project_analytic = budget._ns_get_project_analytic_account(budget.project_id)
            if not budget.analytic_account_id:
                raise ValidationError(
                    _(
                        "Project '%(project)s' must have an analytic account before creating a budget. "
                        "Set the analytic account on the project and try again.",
                        project=budget.project_id.display_name,
                    )
                )
            if project_analytic and budget.analytic_account_id != project_analytic:
                raise ValidationError(
                    _(
                        "The budget analytic account must match the project's analytic account (%(project)s).",
                        project=budget.project_id.display_name,
                    )
                )

    def action_set_draft(self):
        self.write({"state": "draft"})

    def action_set_active(self):
        for budget in self:
            project_analytic = budget._ns_get_project_analytic_account(budget.project_id)
            if not project_analytic:
                raise ValidationError(
                    _(
                        "Project '%(project)s' must have an analytic account before activating a budget.",
                        project=budget.project_id.display_name,
                    )
                )
        self.write({"state": "active"})

    def action_set_closed(self):
        self.write({"state": "closed"})

    @api.depends(
        "project_id",
        "analytic_account_id",
        "company_id",
        "currency_id",
        "amount_planned_total",
        "threshold_watch",
        "threshold_risk",
        "threshold_block",
        "state",
        "active",
        "line_ids.amount_planned",
        "line_ids.category",
    )
    def _compute_budget_amounts(self):
        for budget in self:
            amounts = budget._get_budget_amounts()
            budget.amount_lines_total = amounts["lines_total"]
            budget.amount_committed = amounts["committed"]
            budget.amount_actual_purchase = amounts["actual_purchase"]
            budget.amount_actual_timesheet = amounts["actual_timesheet"]
            budget.amount_actual = amounts["actual"]
            budget.amount_consumed = amounts["consumed"]
            budget.amount_remaining = amounts["remaining"]
            budget.consumption_rate = amounts["rate"]
            budget.status = amounts["status"]
            budget.has_timesheet_cost_warning = amounts["timesheet_cost_warning"]

    def _get_budget_amounts(self, extra_committed=0.0, extra_actual_purchase=0.0):
        """Return budget figures as a dict.

        extra_committed / extra_actual_purchase are used by blocking checks to
        simulate the impact of a not-yet-committed operation.
        """
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        company = self.company_id
        planned = self.amount_planned_total or 0.0
        lines_total = sum(self.line_ids.mapped("amount_planned"))
        committed = self._compute_committed_amount() + (extra_committed or 0.0)
        actual_purchase = self._compute_actual_purchase_amount() + (extra_actual_purchase or 0.0)
        actual_timesheet, timesheet_cost_warning = self._compute_actual_timesheet_amount()
        actual = actual_purchase + actual_timesheet
        consumed = committed + actual
        remaining = planned - consumed
        rate = (consumed / planned * 100.0) if planned else 0.0
        status = self._get_status_for_rate(rate)
        return {
            "currency": currency,
            "company": company,
            "planned": planned,
            "lines_total": lines_total,
            "committed": committed,
            "actual_purchase": actual_purchase,
            "actual_timesheet": actual_timesheet,
            "actual": actual,
            "consumed": consumed,
            "remaining": remaining,
            "rate": rate,
            "status": status,
            "timesheet_cost_warning": timesheet_cost_warning,
        }

    def _get_status_for_rate(self, rate):
        self.ensure_one()
        if rate >= self.threshold_block:
            return "over"
        if rate >= self.threshold_risk:
            return "risk"
        if rate >= self.threshold_watch:
            return "watch"
        return "under_control"

    def _get_analytic_percent(self, distribution):
        self.ensure_one()
        account_id = self.analytic_account_id.id
        if not distribution or not account_id:
            return 0.0
        account_key = str(account_id)
        percent = 0.0
        for key, value in distribution.items():
            account_ids = [part.strip() for part in str(key).split(",") if part.strip()]
            if account_key in account_ids:
                percent += float(value or 0.0)
        return percent

    def _compute_committed_amount(self):
        self.ensure_one()
        account = self.analytic_account_id
        if not account or not self.project_id:
            return 0.0
        # sudo() justified: read-only aggregation of PO lines for budget control;
        # no data is exposed to the user beyond the computed budget totals and no
        # write is performed.
        purchase_lines = self.env["purchase.order.line"].sudo().search([
            ("order_id.state", "in", ("purchase", "done")),
            ("company_id", "=", self.company_id.id),
            ("display_type", "=", False),
            ("analytic_distribution", "!=", False),
        ])
        total = 0.0
        company_currency = self.company_id.currency_id
        for line in purchase_lines:
            percent = self._get_analytic_percent(line.analytic_distribution)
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
            date = line.order_id.date_approve or line.order_id.date_order or fields.Date.context_today(self)
            total += order_currency._convert(amount, company_currency, self.company_id, date, round=False)
        return total

    def _compute_actual_purchase_amount(self):
        self.ensure_one()
        account = self.analytic_account_id
        if not account or not self.project_id:
            return 0.0
        # sudo() justified: read-only aggregation of posted vendor bill/refund lines
        # for budget control; no data is exposed/written, only totals are computed.
        move_lines = self.env["account.move.line"].sudo().search([
            ("parent_state", "=", "posted"),
            ("move_id.move_type", "in", ("in_invoice", "in_refund")),
            ("company_id", "=", self.company_id.id),
            ("display_type", "not in", ("line_section", "line_note")),
            ("analytic_distribution", "!=", False),
        ])
        total = 0.0
        for line in move_lines:
            percent = self._get_analytic_percent(line.analytic_distribution)
            if not percent:
                continue
            # balance is signed in company currency (debit positive for vendor bills,
            # credit negative for vendor refunds), which matches the PRD sign convention.
            total += (line.balance or 0.0) * (percent / 100.0)
        return total

    def _compute_actual_timesheet_amount(self):
        self.ensure_one()
        if not self.project_id:
            return 0.0, False
        domain = [
            ("project_id", "=", self.project_id.id),
            ("company_id", "=", self.company_id.id),
            ("move_line_id", "=", False),
        ]
        # sudo() justified: read-only aggregation of analytic lines for budget
        # control; no data is exposed/written, only totals are computed.
        # TODO(M2): `move_line_id = False` is used as a proxy to exclude
        # vendor-bill analytic lines and avoid double counting with actual
        # purchases. This may also exclude/retain unexpected entries depending on
        # accounting configuration; validate with real timesheet+vendor-bill data.
        analytic_lines = self.env["account.analytic.line"].sudo().search(domain)
        if not analytic_lines:
            return 0.0, False
        # Analytic convention: cost is negative amount. Budget real cost is the opposite.
        amount = -sum(analytic_lines.mapped("amount"))
        missing_cost = any(
            (not line.amount) and (line.unit_amount or 0.0) > 0.0
            for line in analytic_lines
        )
        return amount, missing_cost

    def _get_overrun_message(self, operation_label, operation_amount, extra_committed=0.0, extra_actual_purchase=0.0):
        self.ensure_one()
        amounts = self._get_budget_amounts(
            extra_committed=extra_committed,
            extra_actual_purchase=extra_actual_purchase,
        )
        currency = amounts["currency"]
        projected = amounts["consumed"]
        overrun = projected - amounts["planned"]
        return _(
            "Budget overrun blocked for project '%(project)s'.\n"
            "Budget: %(budget)s\n"
            "Planned: %(planned)s\n"
            "Consumed (before operation impact): %(current)s\n"
            "Operation: %(operation)s (%(operation_amount)s)\n"
            "Projected consumed: %(projected)s\n"
            "Overrun: %(overrun)s\n"
            "Block threshold: %(threshold)s%%",
            project=self.project_id.display_name,
            budget=self.display_name,
            planned=self._format_budget_amount(amounts["planned"], currency),
            current=self._format_budget_amount(amounts["consumed"] - (extra_committed or 0.0) - (extra_actual_purchase or 0.0), currency),
            operation=operation_label,
            operation_amount=self._format_budget_amount(operation_amount, currency),
            projected=self._format_budget_amount(projected, currency),
            overrun=self._format_budget_amount(overrun, currency),
            threshold=self.threshold_block,
        )

    def _format_budget_amount(self, amount, currency):
        return f"{amount:,.2f} {currency.name or ''}".strip()

    def _check_overrun_for_amount(self, operation_label, operation_amount, extra_committed=0.0, extra_actual_purchase=0.0):
        """Raise UserError when blocking is enabled and projected amount reaches/exceeds threshold.

        The boundary is aligned with budget status (`>= threshold_block` => over),
        as required by the PRD overrun rule.
        """
        self.ensure_one()
        if not self.block_enabled or self.state != "active" or not self.active:
            return
        amounts = self._get_budget_amounts(
            extra_committed=extra_committed,
            extra_actual_purchase=extra_actual_purchase,
        )
        planned = amounts["planned"]
        if planned <= 0.0:
            return
        projected_rate = amounts["consumed"] / planned * 100.0
        if projected_rate >= self.threshold_block:
            raise UserError(
                self._get_overrun_message(
                    operation_label=operation_label,
                    operation_amount=operation_amount,
                    extra_committed=extra_committed,
                    extra_actual_purchase=extra_actual_purchase,
                )
            )
