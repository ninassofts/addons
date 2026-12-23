from odoo import _, api, models
from odoo.exceptions import ValidationError


class StockLocation(models.Model):
    _inherit = "stock.location"

    @api.constrains("barcode")
    def _check_unique_location_barcode(self):
        checked = self.filtered(lambda loc: (loc.barcode or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility; no sensitive
        # data is exposed beyond the conflicting location display name.
        all_locations = self.sudo().with_context(active_test=False).search(
            [("barcode", "!=", False)]
        )
        for location in checked:
            barcode = (location.barcode or "").strip()
            duplicates = all_locations.filtered(
                lambda loc, lid=location.id, b=barcode: (
                    loc.id != lid and (loc.barcode or "").strip() == b
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The location barcode '%(barcode)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique barcode.",
                    barcode=barcode,
                    names=names,
                    more=more,
                ))
