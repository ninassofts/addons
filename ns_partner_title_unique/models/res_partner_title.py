from odoo import _, api, models
from odoo.exceptions import UserError


class ResPartnerTitle(models.Model):
    _inherit = "res.partner.title"

    @api.constrains("name")
    def _check_unique_title_name(self):
        for title in self:
            name = (title.name or "").strip()
            if not name:
                # Ignore empty values as per specification.
                continue

            normalized = name.casefold()
            # Defensively search across archived records as well (active_test=False).
            # No SQL unique constraint at install to avoid blocking existing databases.
            # Titles are a very small table; compare in Python to guarantee
            # trimmed + case-insensitive matching regardless of DB collation/wildcards.
            candidates = self.with_context(active_test=False).search([("id", "!=", title.id)])
            duplicates = candidates.filtered(
                lambda t: (t.name or "").strip().casefold() == normalized
            )
            if duplicates:
                raise UserError(
                    _(
                        "The partner title '%(name)s' already exists. "
                        "Please use a unique title name (comparison ignores case and surrounding spaces).",
                        name=name,
                    )
                )
