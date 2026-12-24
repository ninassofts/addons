from odoo import _, api, models
from odoo.exceptions import UserError


class ProductAttribute(models.Model):
    _inherit = "product.attribute"

    @api.constrains("name")
    def _check_unique_product_attribute_name(self):
        for attribute in self:
            name = (attribute.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            # Check duplicates within the same batch (create/write multi-record).
            batch_duplicates = self.filtered(
                lambda rec, current=attribute, normalized_name=normalized: rec.id != current.id
                and (rec.name or "").strip().casefold() == normalized_name
            )
            if batch_duplicates:
                raise UserError(
                    _(
                        "A product attribute named '%(name)s' already exists. "
                        "Attribute names must be unique (case-insensitive, ignoring extra spaces).",
                        name=name,
                    )
                )
            # Search across archived records defensively (active_test=False).
            others = self.with_context(active_test=False).search(
                [
                    ("id", "not in", self.ids),
                    ("name", "=ilike", name),
                ]
            )
            duplicates = others.filtered(
                lambda rec, normalized_name=normalized: (rec.name or "").strip().casefold()
                == normalized_name
            )
            if duplicates:
                raise UserError(
                    _(
                        "A product attribute named '%(name)s' already exists. "
                        "Attribute names must be unique (case-insensitive, ignoring extra spaces).",
                        name=name,
                    )
                )
