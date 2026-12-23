from odoo import _, api, models
from odoo.exceptions import ValidationError


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    @api.constrains("serial_no")
    def _check_unique_serial_no(self):
        checked = self.filtered(lambda e: (e.serial_no or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility; no sensitive
        # data is exposed beyond the conflicting equipment display name.
        all_equipments = self.sudo().with_context(active_test=False).search(
            [("serial_no", "!=", False)]
        )
        for equipment in checked:
            serial = (equipment.serial_no or "").strip().lower()
            duplicates = all_equipments.filtered(
                lambda eq, eid=equipment.id, s=serial: (
                    eq.id != eid and (eq.serial_no or "").strip().lower() == s
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The equipment serial number '%(serial)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique serial number.",
                    serial=(equipment.serial_no or "").strip(),
                    names=names,
                    more=more,
                ))
