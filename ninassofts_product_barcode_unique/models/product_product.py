from odoo import _, api, models
from odoo.exceptions import UserError


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.constrains("barcode")
    def _check_barcode_unique(self):
        """Block duplicate barcodes (trimmed exact match). Empty values are ignored."""
        for product in self:
            barcode = (product.barcode or "").strip()
            if not barcode:
                continue
            # System-level integrity check: search across all companies/archived products.
            candidates = (
                self.sudo()
                .with_context(active_test=False)
                .search([("id", "!=", product.id), ("barcode", "ilike", barcode)])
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
