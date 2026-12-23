from odoo import _, api, models
from odoo.exceptions import UserError


class StockStorageCategory(models.Model):
    _inherit = "stock.storage.category"

    @api.constrains("name")
    def _check_unique_storage_category_name(self):
        for category in self:
            name = (category.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            candidates = self.with_context(active_test=False).search(
                [("id", "!=", category.id)]
            )
            duplicates = candidates.filtered(
                lambda other, normalized=normalized: (
                    (other.name or "").strip().casefold() == normalized
                )
            )
            if duplicates:
                raise UserError(
                    _(
                        "A storage category named '%(name)s' already exists. "
                        "Please choose a unique name.",
                        name=name,
                    )
                )
