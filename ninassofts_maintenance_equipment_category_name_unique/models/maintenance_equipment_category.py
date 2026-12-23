from odoo import _, api, models
from odoo.exceptions import UserError


class MaintenanceEquipmentCategory(models.Model):
    _inherit = "maintenance.equipment.category"

    @api.constrains("name")
    def _check_unique_equipment_category_name(self):
        """Prevent duplicate category names (trimmed, case-insensitive).

        The check is intentionally implemented in Python (no SQL unique constraint)
        so existing duplicate data does not block module installation or upgrades.
        Archived records are included defensively via active_test=False.
        """
        to_check = self.filtered(lambda record: (record.name or "").strip())
        if not to_check:
            return

        # Detect duplicates within the same write/create batch.
        seen = {}
        for record in to_check:
            normalized = (record.name or "").strip().casefold()
            if normalized in seen:
                raise UserError(
                    _(
                        "The equipment category name '%(name)s' already exists. "
                        "Please use a unique name.",
                        name=(record.name or "").strip(),
                    )
                )
            seen[normalized] = record

        # Check against existing categories (including archived, defensively).
        others = self.with_context(active_test=False).search([("id", "not in", self.ids)])
        existing = {}
        for other in others:
            other_name = (other.name or "").strip()
            if other_name:
                existing.setdefault(other_name.casefold(), other_name)

        for record in to_check:
            normalized = (record.name or "").strip().casefold()
            if normalized in existing:
                raise UserError(
                    _(
                        "The equipment category name '%(name)s' already exists. "
                        "Please use a unique name.",
                        name=(record.name or "").strip(),
                    )
                )
