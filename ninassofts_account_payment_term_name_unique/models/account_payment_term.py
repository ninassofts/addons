# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import UserError


class AccountPaymentTerm(models.Model):
    _inherit = "account.payment.term"

    @api.constrains("name", "company_id")
    def _check_unique_payment_term_name(self):
        """Block duplicate payment term names (trimmed, case-insensitive).

        Implemented in Python (not SQL) so databases with historical duplicates
        can still install/upgrade this module. The check ignores empty names
        (core required validation applies) and searches across archived records
        defensively. Comparison is scoped per company when company_id exists.
        """
        for term in self:
            name = (term.name or "").strip()
            if not name:
                continue
            name_norm = name.casefold()
            domain = [("id", "!=", term.id)]
            if "company_id" in self._fields:
                domain.append(("company_id", "=", term.company_id.id or False))
            # sudo() is used for data-integrity coverage (archived/other users'
            # records); the error message only echoes the user-provided name.
            candidates = self.with_context(active_test=False).sudo().search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_norm:
                    raise UserError(
                        _(
                            "A payment term named '%(name)s' already exists. "
                            "Please choose a unique name.",
                            name=name,
                        )
                    )
