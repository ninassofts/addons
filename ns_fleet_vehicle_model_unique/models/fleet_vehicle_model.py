from odoo import _, api, models
from odoo.exceptions import UserError


class FleetVehicleModel(models.Model):
    _inherit = "fleet.vehicle.model"

    @api.constrains("name", "brand_id")
    def _check_unique_name_per_brand(self):
        """Block duplicate model names within the same brand.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        Archived records are included defensively to avoid reactivating a
        duplicate. No SQL unique constraint is added to keep existing databases
        installable.
        """
        for record in self:
            name = (record.name or "").strip()
            if not name or not record.brand_id:
                continue
            domain = [
                ("id", "!=", record.id),
                ("brand_id", "=", record.brand_id.id),
            ]
            candidates = self.with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name.casefold():
                    raise UserError(
                        _(
                            "A vehicle model named '%(name)s' already exists for brand "
                            "'%(brand)s'. Please use a unique model name per brand.",
                            name=name,
                            brand=record.brand_id.display_name,
                        )
                    )
