from odoo import _, api, models
from odoo.exceptions import ValidationError


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    @api.constrains("name")
    def _check_unique_pricelist_name(self):
        checked = self.filtered(lambda r: (r.name or "").strip())
        if not checked:
            return
        # pricelist name is translatable; search broadly and compare in python
        all_records = self.sudo().with_context(active_test=False).search([])
        for rec in checked:
            name = (rec.name or "").strip().lower()
            duplicates = all_records.filtered(lambda rr, rid=rec.id, n=name: rr.id != rid and (rr.name or "").strip().lower() == n)
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The pricelist name '%(name)s' is already used by: %(names)s%(more)s.\nPlease use a unique name.",
                    name=(rec.name or "").strip(), names=names, more=more,
                ))
