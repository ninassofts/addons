from odoo import _, api, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.constrains("barcode")
    def _check_barcode_unique(self):
        """Defensive duplicate-barcode check on templates.

        In Odoo 18 the barcode is stored on product.product, but this guard
        covers cases where barcode is written through product.template.
        """
        if "barcode" not in self._fields:
            return
        for template in self:
            barcode = (template.barcode or "").strip()
            if not barcode:
                continue
            variants = template.with_context(active_test=False).product_variant_ids
            variant_ids = variants.ids
            domain = [("barcode", "ilike", barcode)]
            if variant_ids:
                domain.append(("id", "not in", variant_ids))
            # System-level integrity check: search across all companies/archived products.
            candidates = (
                self.env["product.product"]
                .sudo()
                .with_context(active_test=False)
                .search(domain)
            )
            duplicates = candidates.filtered(
                lambda p, b=barcode: (p.barcode or "").strip() == b
            )
            if duplicates:
                duplicate = duplicates[:1]
                raise UserError(
                    _(
                        "The barcode '%(barcode)s' is already assigned to product "
                        "'%(product)s'. Please use a unique barcode.",
                        barcode=barcode,
                        product=duplicate.display_name,
                    )
                )
