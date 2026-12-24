from odoo import api, models, _
from odoo.exceptions import UserError


class MaintenanceStage(models.Model):
    _inherit = "maintenance.stage"

    @api.constrains("name")
    def _check_unique_stage_name(self):
        """Block duplicate stage names (trimmed, case-insensitive).

        Defensive notes:
        - maintenance.stage has no active/company_id in Odoo 18 (global model);
          we still search with active_test=False for robustness.
        - Comparison is done in Python to catch surrounding-space differences
          on both sides (including existing DB values with spaces).
        - No SQL unique constraint is added to avoid install failures on DBs that
          already contain duplicates.
        """
        # Normalize names of records being validated (ignore empty).
        normalized = {}
        for stage in self:
            name = (stage.name or "").strip()
            if not name:
                continue
            key = name.casefold()
            if key in normalized:
                raise UserError(
                    _(
                        "A maintenance stage named '%(name)s' already exists. "
                        "Please choose a unique stage name.",
                        name=name,
                    )
                )
            normalized[key] = name

        if not normalized:
            return

        others = self.with_context(active_test=False).search([("id", "not in", self.ids)])
        for other in others:
            other_name = (other.name or "").strip()
            if not other_name:
                continue
            key = other_name.casefold()
            if key in normalized:
                raise UserError(
                    _(
                        "A maintenance stage named '%(name)s' already exists. "
                        "Please choose a unique stage name.",
                        name=normalized[key],
                    )
                )
