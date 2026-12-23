from odoo import _, api, models
from odoo.exceptions import UserError


class AccountFiscalPosition(models.Model):
    _inherit = "account.fiscal.position"

    @api.constrains("name", "company_id")
    def _check_unique_fiscal_position_name(self):
        """Block duplicate fiscal position names (trimmed, case-insensitive).

        The check is performed in Python only (no SQL unique constraint) to avoid
        installation failures on databases that already contain duplicates.
        Archived records are included defensively to prevent reactivation conflicts.
        """
        for position in self:
            name = (position.name or "").strip()
            if not name:
                continue

            domain = [
                ("id", "!=", position.id),
                ("name", "=ilike", name),
            ]
            if position.company_id:
                domain.append(("company_id", "in", [position.company_id.id, False]))

            candidates = self.with_context(active_test=False).search(domain)
            duplicates = candidates.filtered(
                lambda candidate, name=name: (candidate.name or "").strip().casefold() == name.casefold()
                and (
                    not position.company_id
                    or not candidate.company_id
                    or candidate.company_id == position.company_id
                )
            )
            if duplicates:
                raise UserError(
                    _(
                        "A fiscal position named '%(name)s' already exists. "
                        "Please use a unique name to avoid tax configuration errors.",
                        name=name,
                    )
                )
