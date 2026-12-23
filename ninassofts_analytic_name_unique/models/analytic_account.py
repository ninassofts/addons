from odoo import api, models, _
from odoo.exceptions import UserError


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    @api.constrains("name")
    def _check_unique_analytic_account_name(self):
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue
            domain = [
                ("id", "!=", record.id),
                ("name", "=ilike", name),
            ]
            # Scope by company when the field exists (multi-company safety).
            if "company_id" in self._fields:
                if record.company_id:
                    domain.append(("company_id", "in", [record.company_id.id, False]))
                else:
                    domain.append(("company_id", "=", False))
            others = self.with_context(active_test=False).sudo().search(domain, limit=1)
            if others:
                raise UserError(
                    _("The analytic account name '%(name)s' already exists (same name, case-insensitive). Please use a unique name.", name=name)
                )
