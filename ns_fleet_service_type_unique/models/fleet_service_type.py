from odoo import _, api, models
from odoo.exceptions import UserError


class FleetServiceType(models.Model):
    _inherit = "fleet.service.type"

    @api.constrains("name", "category")
    def _check_unique_service_type_name(self):
        """Prevent duplicate service type names within the same category.

        Comparison is trimmed and case-insensitive (casefold). Empty names are
        ignored. No SQL unique constraint is used so existing databases with
        duplicates can still install/upgrade; the constraint is enforced on
        create/write via Python.
        """
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            name_key = name.casefold()
            category = rec.category

            # Defensively search across archived records (active_test=False),
            # even though fleet.service.type has no active field in standard Odoo.
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", rec.id),
                ("category", "=", category),
            ])
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "A service type named '%(name)s' already exists for the "
                            "category '%(category)s'. Please use a different name.",
                            name=candidate_name,
                            category=category,
                        )
                    )

            # Also guard against duplicates within the same write/create batch.
            for other in self:
                if other.id == rec.id:
                    continue
                other_name = (other.name or "").strip()
                if other.category == category and other_name and other_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "A service type named '%(name)s' already exists for the "
                            "category '%(category)s'. Please use a different name.",
                            name=other_name,
                            category=category,
                        )
                    )
