from odoo import _, api, models
from odoo.exceptions import UserError


class AccountAnalyticPlan(models.Model):
    _inherit = "account.analytic.plan"

    @api.constrains("name")
    def _check_unique_analytic_plan_name(self):
        for plan in self:
            name = (plan.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            candidates = self.with_context(active_test=False).search(
                [("id", "!=", plan.id), ("name", "!=", False)]
            )
            duplicate = candidates.filtered(
                lambda candidate, normalized=normalized: (
                    (candidate.name or "").strip().casefold() == normalized
                )
            )[:1]
            if duplicate:
                raise UserError(
                    _(
                        "The analytic plan name '%(name)s' already exists. "
                        "Please use a unique name.",
                        name=name,
                    )
                )
