from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class NsProjectBudgetLine(models.Model):
    _name = "ns.project.budget.line"
    _description = "Project Budget Line"
    _order = "sequence, id"

    budget_id = fields.Many2one(
        "ns.project.budget",
        string="Budget",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="budget_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        related="budget_id.currency_id",
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(default=10)
    category = fields.Selection(
        [
            ("purchase_material", "Purchases / Materials"),
            ("subcontracting", "Subcontracting"),
            ("internal_time", "Internal Time"),
            ("other", "Other"),
        ],
        string="Category",
        required=True,
        default="purchase_material",
    )
    name = fields.Char(string="Label", required=True)
    amount_planned = fields.Monetary(
        string="Planned Amount",
        currency_field="currency_id",
    )
    amount_committed = fields.Monetary(
        string="Committed",
        currency_field="currency_id",
        compute="_compute_line_amounts",
    )
    amount_actual = fields.Monetary(
        string="Actual",
        currency_field="currency_id",
        compute="_compute_line_amounts",
    )
    amount_remaining = fields.Monetary(
        string="Remaining",
        currency_field="currency_id",
        compute="_compute_line_amounts",
    )
    consumption_rate = fields.Float(
        string="Consumption Rate (%)",
        compute="_compute_line_amounts",
        aggregator="avg",
    )
    status = fields.Selection(
        [
            ("under_control", "Under Control"),
            ("watch", "Watch"),
            ("risk", "At Risk"),
            ("over", "Over Budget"),
        ],
        string="Status",
        compute="_compute_line_amounts",
    )

    _sql_constraints = [
        (
            "amount_planned_non_negative",
            "CHECK(amount_planned >= 0)",
            "The planned amount on a budget line must be positive or zero.",
        ),
    ]

    @api.constrains("amount_planned")
    def _check_amount_planned(self):
        for line in self:
            if line.amount_planned < 0:
                raise ValidationError(_("A budget line planned amount cannot be negative."))

    @api.depends(
        "amount_planned",
        "category",
        "budget_id.amount_planned_total",
        "budget_id.amount_committed",
        "budget_id.amount_actual_purchase",
        "budget_id.amount_actual_timesheet",
        "budget_id.threshold_watch",
        "budget_id.threshold_risk",
        "budget_id.threshold_block",
        "budget_id.line_ids.amount_planned",
        "budget_id.line_ids.category",
    )
    def _compute_line_amounts(self):
        for line in self:
            budget = line.budget_id
            if not budget:
                line.amount_committed = 0.0
                line.amount_actual = 0.0
                line.amount_remaining = line.amount_planned or 0.0
                line.consumption_rate = 0.0
                line.status = "under_control"
                continue

            committed = 0.0
            actual = 0.0
            if line.category == "internal_time":
                # Timesheet actuals are allocated to internal-time lines proportionally
                # to their planned amount. This keeps the line total coherent.
                time_lines = budget.line_ids.filtered(lambda l: l.category == "internal_time")
                time_planned_total = sum(time_lines.mapped("amount_planned"))
                if time_planned_total > 0:
                    share = (line.amount_planned or 0.0) / time_planned_total
                elif time_lines:
                    share = 1.0 / len(time_lines)
                else:
                    share = 0.0
                actual = (budget.amount_actual_timesheet or 0.0) * share
            else:
                # Purchase committed/actual are allocated proportionally across
                # non-time categories as an indicative distribution (global totals
                # remain authoritative on the budget).
                purchase_lines = budget.line_ids.filtered(lambda l: l.category != "internal_time")
                purchase_planned_total = sum(purchase_lines.mapped("amount_planned"))
                if purchase_planned_total > 0:
                    share = (line.amount_planned or 0.0) / purchase_planned_total
                elif purchase_lines:
                    share = 1.0 / len(purchase_lines)
                else:
                    share = 0.0
                committed = (budget.amount_committed or 0.0) * share
                actual = (budget.amount_actual_purchase or 0.0) * share

            consumed = committed + actual
            planned = line.amount_planned or 0.0
            remaining = planned - consumed
            rate = (consumed / planned * 100.0) if planned else 0.0
            line.amount_committed = committed
            line.amount_actual = actual
            line.amount_remaining = remaining
            line.consumption_rate = rate
            line.status = budget._get_status_for_rate(rate)
