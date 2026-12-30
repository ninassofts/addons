from odoo import _, api, fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    ns_budget_ids = fields.One2many(
        "ns.project.budget",
        "project_id",
        string="Budgets",
    )
    ns_active_budget_id = fields.Many2one(
        "ns.project.budget",
        string="Active Budget",
        compute="_compute_ns_budget_info",
    )
    ns_budget_count = fields.Integer(
        string="Budget Count",
        compute="_compute_ns_budget_info",
    )
    ns_budget_state = fields.Selection(
        related="ns_active_budget_id.state",
        string="Budget State",
        readonly=True,
    )
    ns_budget_status = fields.Selection(
        related="ns_active_budget_id.status",
        string="Budget Status",
        readonly=True,
    )
    ns_budget_planned = fields.Monetary(
        string="Budget Planned",
        currency_field="currency_id",
        compute="_compute_ns_budget_info",
    )
    ns_budget_committed = fields.Monetary(
        string="Budget Committed",
        currency_field="currency_id",
        compute="_compute_ns_budget_info",
    )
    ns_budget_actual = fields.Monetary(
        string="Budget Actual",
        currency_field="currency_id",
        compute="_compute_ns_budget_info",
    )
    ns_budget_remaining = fields.Monetary(
        string="Budget Remaining",
        currency_field="currency_id",
        compute="_compute_ns_budget_info",
    )
    ns_budget_consumption_rate = fields.Float(
        string="Budget Consumption Rate (%)",
        compute="_compute_ns_budget_info",
    )
    ns_budget_currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        string="Budget Currency",
        readonly=True,
    )

    @api.depends("ns_budget_ids", "ns_budget_ids.state", "ns_budget_ids.active")
    def _compute_ns_budget_info(self):
        for project in self:
            budgets = project.ns_budget_ids.filtered(lambda b: b.active)
            active_budget = budgets.filtered(lambda b: b.state == "active")[:1]
            project.ns_active_budget_id = active_budget
            project.ns_budget_count = len(budgets)
            project.ns_budget_planned = active_budget.amount_planned_total if active_budget else 0.0
            project.ns_budget_committed = active_budget.amount_committed if active_budget else 0.0
            project.ns_budget_actual = active_budget.amount_actual if active_budget else 0.0
            project.ns_budget_remaining = active_budget.amount_remaining if active_budget else 0.0
            project.ns_budget_consumption_rate = active_budget.consumption_rate if active_budget else 0.0

    def action_view_ns_budgets(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("ns_project_budget_guard.action_ns_project_budget")
        action["domain"] = [("project_id", "=", self.id)]
        action["context"] = {
            "default_project_id": self.id,
            "default_name": _("Budget - %s", self.name),
        }
        if self.ns_active_budget_id:
            action["res_id"] = self.ns_active_budget_id.id
            action["views"] = [(self.env.ref("ns_project_budget_guard.view_ns_project_budget_form").id, "form")]
            action["view_mode"] = "form"
        elif self.ns_budget_count == 0:
            action["views"] = [(self.env.ref("ns_project_budget_guard.view_ns_project_budget_form").id, "form")]
            action["view_mode"] = "form"
        return action
