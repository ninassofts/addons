from odoo import _, api, models
from odoo.exceptions import UserError


class FleetVehicleModelBrand(models.Model):
    _inherit = "fleet.vehicle.model.brand"

    @api.constrains("name")
    def _check_unique_brand_name(self):
        for brand in self:
            name = (brand.name or "").strip()
            if not name:
                continue

            domain = [("id", "!=", brand.id)]
            # active_test=False to detect conflicts against archived brands too.
            candidates = self.with_context(active_test=False).search(domain)

            name_key = name.casefold()
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "A vehicle brand named \"%(name)s\" already exists. "
                            "Please choose a unique name.",
                            name=candidate_name,
                        )
                    )
