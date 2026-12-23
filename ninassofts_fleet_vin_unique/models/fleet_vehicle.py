from odoo import _, api, models
from odoo.exceptions import ValidationError


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    @api.constrains("vin_sn")
    def _check_unique_vin_sn(self):
        checked = self.filtered(lambda v: (v.vin_sn or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility; no sensitive
        # data is exposed beyond the conflicting vehicle display name.
        all_vehicles = self.sudo().with_context(active_test=False).search(
            [("vin_sn", "!=", False)]
        )
        for vehicle in checked:
            vin = (vehicle.vin_sn or "").strip().lower()
            duplicates = all_vehicles.filtered(
                lambda vv, vid=vehicle.id, vvin=vin: (
                    vv.id != vid and (vv.vin_sn or "").strip().lower() == vvin
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The VIN / chassis number '%(vin)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique VIN / chassis number.",
                    vin=(vehicle.vin_sn or "").strip(),
                    names=names,
                    more=more,
                ))
