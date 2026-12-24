from odoo import _, api, models
from odoo.exceptions import UserError


class ProductAttributeValue(models.Model):
    _inherit = "product.attribute.value"

    @api.constrains("name", "attribute_id")
    def _check_unique_name_per_attribute(self):
        """Prevent duplicate attribute value names within the same attribute.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        Archived values are included defensively to avoid reintroducing duplicates.
        No SQL unique constraint is added at install to avoid blocking on existing data.
        """
        seen = {}
        for rec in self:
            name = (rec.name or "").strip()
            if not name or not rec.attribute_id:
                continue
            name_key = name.casefold()
            attr_key = rec.attribute_id.id
            seen_key = (attr_key, name_key)
            if seen_key in seen:
                raise UserError(_(
                    "The attribute value '%(value)s' already exists for attribute '%(attribute)s'. "
                    "Please use a unique name (comparison ignores case and surrounding spaces).",
                    value=name,
                    attribute=rec.attribute_id.display_name,
                ))
            seen[seen_key] = rec.id
            # Search across archived values defensively (active_test=False).
            others = self.with_context(active_test=False).search([
                ("attribute_id", "=", attr_key),
                ("id", "not in", self.ids),
            ])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_key:
                    raise UserError(_(
                        "The attribute value '%(value)s' already exists for attribute '%(attribute)s'. "
                        "Please use a unique name (comparison ignores case and surrounding spaces).",
                        value=name,
                        attribute=rec.attribute_id.display_name,
                    ))
