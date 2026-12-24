from odoo import _, api, models
from odoo.exceptions import UserError


class ProductCategory(models.Model):
    _inherit = "product.category"

    @api.constrains("name", "parent_id")
    def _check_unique_category_name_per_parent(self):
        for category in self:
            name = (category.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            parent_id = category.parent_id.id or False

            # Defensively check duplicates within the same write/create batch.
            for other in self:
                if other.id == category.id:
                    continue
                other_name = (other.name or "").strip()
                if not other_name:
                    continue
                if (other.parent_id.id or False) == parent_id and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            'A product category named "%(name)s" already exists under the same parent. '
                            "Please choose a different name.",
                            name=name,
                        )
                    )

            siblings = self.with_context(active_test=False).search([
                ("id", "not in", self.ids),
                ("parent_id", "=", parent_id),
            ])
            for sibling in siblings:
                sibling_name = (sibling.name or "").strip()
                if sibling_name and sibling_name.casefold() == normalized:
                    raise UserError(
                        _(
                            'A product category named "%(name)s" already exists under the same parent. '
                            "Please choose a different name.",
                            name=name,
                        )
                    )
