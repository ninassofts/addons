from odoo import _, api, models
from odoo.exceptions import UserError


class MailActivityPlan(models.Model):
    _inherit = "mail.activity.plan"

    @api.constrains("name", "company_id")
    def _check_unique_name_company(self):
        for plan in self:
            name = (plan.name or "").strip()
            if not name:
                continue
            domain = [
                ("id", "!=", plan.id),
                ("company_id", "=", plan.company_id.id),
            ]
            # active_test=False to defensively catch archived duplicates too.
            candidates = self.with_context(active_test=False).search(domain)
            name_key = name.casefold()
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "An activity plan named '%(name)s' already exists for "
                            "the company '%(company)s'. Please choose a unique name.",
                            name=name,
                            company=plan.company_id.display_name or _("All companies"),
                        )
                    )