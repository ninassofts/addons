from odoo import _, api, models
from odoo.exceptions import UserError


class UomCategory(models.Model):
    _inherit = "uom.category"

    @api.constrains("name")
    def _check_unique_category_name(self):
        """Prevent duplicate UoM category names (trimmed, case-insensitive).

        The check is done in Python (no SQL unique constraint) to avoid
        blocking installation on databases that already contain duplicates.
        Archived categories are included defensively.
        """
        to_check = self.filtered(lambda c: (c.name or "").strip())
        if not to_check:
            return

        # Check against other categories (including archived ones).
        others = self.with_context(active_test=False).search([("id", "not in", self.ids)])
        existing = {}
        for category in others:
            other_name = (category.name or "").strip()
            if other_name:
                existing.setdefault(other_name.casefold(), category.name)

        for category in to_check:
            normalized = (category.name or "").strip().casefold()
            if normalized in existing:
                raise UserError(
                    _(
                        "A Unit of Measure category named '%(name)s' already exists. "
                        "Please use a unique category name.",
                        name=existing[normalized],
                    )
                )

        # Guard against duplicates within the same batch (e.g. multi-create).
        seen = {}
        for category in to_check:
            normalized = (category.name or "").strip().casefold()
            previous = seen.get(normalized)
            if previous:
                raise UserError(
                    _(
                        "A Unit of Measure category named '%(name)s' already exists. "
                        "Please use a unique category name.",
                        name=previous,
                    )
                )
            seen[normalized] = (category.name or "").strip()
