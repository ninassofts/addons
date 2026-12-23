from odoo import _, api, models
from odoo.exceptions import UserError


class ProductUom(models.Model):
    _inherit = "product.uom"

    @api.constrains("name")
    def _check_unique_uom_name(self):
        """Block duplicate unit of measure names (trimmed, case-insensitive).

        - Ignores empty names.
        - Searches across archived records (active_test=False) defensively.
        - Uses Python validation only (no SQL unique constraint) to avoid
          breaking existing databases that may already contain duplicates.
        """
        checked = self.filtered(lambda uom: (uom.name or "").strip())
        if not checked:
            return
        # sudo() is used only to read all units of measure for duplicate
        # detection; no data is written with elevated privileges.
        all_uoms = self.sudo().with_context(active_test=False).search([])
        for uom in checked:
            normalized_name = (uom.name or "").strip().casefold()
            duplicates = all_uoms.filtered(
                lambda other, uom_id=uom.id, normalized_name=normalized_name: (
                    other.id != uom_id
                    and (other.name or "").strip().casefold() == normalized_name
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise UserError(
                    _(
                        "The unit of measure name '%(name)s' is already used by: %(names)s%(more)s.\n"
                        "Please choose a unique unit of measure name.",
                        name=(uom.name or "").strip(),
                        names=names,
                        more=more,
                    )
                )
