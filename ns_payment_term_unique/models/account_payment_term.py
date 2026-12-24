from odoo import _, api, models
from odoo.exceptions import UserError


class AccountPaymentTerm(models.Model):
    _inherit = "account.payment.term"

    @api.constrains("name", "company_id")
    def _check_unique_name_company(self):
        for term in self:
            name = (term.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            company_id = term.company_id.id or False
            # Search across archived records defensively (active_test=False) so a
            # duplicate cannot be reactivated later. Scope is per company: same
            # company or both without company are blocked; different companies are allowed.
            candidates = self.with_context(active_test=False).search(
                [
                    ("id", "!=", term.id),
                    ("company_id", "=", company_id),
                ]
            )
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == normalized:
                    company_label = term.company_id.display_name or _("all companies")
                    raise UserError(
                        _(
                            "A payment term named '%(name)s' already exists for %(company)s. "
                            "Please use a unique name.",
                            name=name,
                            company=company_label,
                        )
                    )
