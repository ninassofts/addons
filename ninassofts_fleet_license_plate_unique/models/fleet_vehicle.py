from odoo import _, api, models
from odoo.exceptions import ValidationError


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    @api.constrains("license_plate")
    def _check_unique_license_plate(self):
        checked = self.filtered(lambda v: (v.license_plate or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility; no sensitive
        # data is exposed beyond the conflicting vehicle display name.
        all_vehicles = self.sudo().with_context(active_test=False).search(
            [("license_plate", "!=", False)]
        )
        for vehicle in checked:
            plate = (vehicle.license_plate or "").strip().lower()
            duplicates = all_vehicles.filtered(
                lambda vv, vid=vehicle.id, p=plate: (
                    vv.id != vid and (vv.license_plate or "").strip().lower() == p
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The license plate '%(plate)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique license plate.",
                    plate=(vehicle.license_plate or "").strip(),
                    names=names,
                    more=more,
                ))
