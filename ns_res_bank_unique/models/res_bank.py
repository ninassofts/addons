from odoo import _, api, models
from odoo.exceptions import UserError


class ResBank(models.Model):
    _inherit = "res.bank"

    @api.constrains("name")
    def _check_unique_bank_name(self):
        """Prevent duplicate bank names (trimmed, case-insensitive, global).

        Scope is global: res.bank has no company_id in Odoo base (verified on
        16.0/17.0/18.0/19.0 source). The search includes archived records
        (active_test=False) to avoid reusing a name that exists on an archived
        bank. No SQL unique constraint is added to prevent installation failures
        on databases that already contain duplicates.
        """
        # Normalize and validate current records.
        normalized_by_id = {}
        for bank in self:
            name = (bank.name or "").strip()
            if not name:
                continue
            normalized_by_id[bank.id] = name.casefold()

        # Guard against duplicates inside the same write/create batch.
        seen = {}
        for bank in self:
            normalized = normalized_by_id.get(bank.id)
            if not normalized:
                continue
            if normalized in seen:
                raise UserError(
                    _(
                        "A bank named '%(name)s' already exists. "
                        "Bank names must be unique (case-insensitive, ignoring surrounding spaces).",
                        name=seen[normalized],
                    )
                )
            seen[normalized] = (bank.name or "").strip()

        # Guard against duplicates already stored in database (including archived).
        for bank in self:
            normalized = normalized_by_id.get(bank.id)
            if not normalized:
                continue
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", bank.id),
                ("name", "!=", False),
            ])
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "A bank named '%(name)s' already exists. "
                            "Bank names must be unique (case-insensitive, ignoring surrounding spaces).",
                            name=candidate_name,
                        )
                    )
