from odoo import _, api, models
from odoo.exceptions import UserError


class HrRecruitmentDegree(models.Model):
    _inherit = "hr.recruitment.degree"

    @api.constrains("name")
    def _check_name_unique_case_insensitive(self):
        """Prevent duplicate degree names (trimmed, case-insensitive).

        The check is defensive (active_test=False) so archived records are also
        considered. Empty/blank names are ignored here and left to standard
        required-field validation. No SQL unique constraint is added at install
        to avoid failures on databases that already contain duplicates.
        """
        candidates = self.with_context(active_test=False).search([("id", "not in", self.ids)])
        seen = {}
        for other in candidates:
            other_name = (other.name or "").strip()
            if other_name:
                seen.setdefault(other_name.casefold(), other_name)

        for degree in self:
            name = (degree.name or "").strip()
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                raise UserError(
                    _(
                        "The degree name '%(name)s' already exists. "
                        "Please use a unique name (comparison is case-insensitive and ignores surrounding spaces).",
                        name=name,
                    )
                )
            # Guard against duplicates within the same write/create batch.
            seen[key] = name
