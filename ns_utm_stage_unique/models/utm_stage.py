# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import UserError


class UtmStage(models.Model):
    _inherit = "utm.stage"

    @api.constrains("name")
    def _check_unique_stage_name(self):
        """Prevent duplicate UTM stage names (trimmed, case-insensitive).

        Global scope (no company). Existing duplicates in DB are not blocked at
        install because there is no SQL unique constraint; this Python constraint
        blocks new duplicates/renames.
        """
        for stage in self:
            name = (stage.name or "").strip()
            if not name:
                # Ignore empty values as required by the spec.
                continue
            # Search across archived records defensively (active_test=False).
            # utm.stage has no active/company_id in Odoo 18 core (verified in
            # odoo_src/18.0/addons/utm/models/utm_stage.py), but we keep the
            # defensive context for safety/compatibility.
            others = self.with_context(active_test=False).search([("id", "!=", stage.id)])
            normalized = name.casefold()
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "The UTM stage name '%(name)s' already exists. "
                            "Stage names must be unique (case-insensitive, ignoring "
                            "leading/trailing spaces). Please choose another name.",
                            name=name,
                        )
                    )
