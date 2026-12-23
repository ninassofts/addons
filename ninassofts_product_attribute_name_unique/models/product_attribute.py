from odoo import _, api, models
from odoo.exceptions import UserError


class ProductAttribute(models.Model):
    _inherit = "product.attribute"

    @api.constrains("name")
    def _check_unique_attribute_name(self):
        """Block duplicate attribute names (trimmed, case-insensitive).

        The check is implemented in Python (no SQL unique constraint) so existing
        databases with duplicates can still install/upgrade this module.
        Empty names are ignored here and left to standard field validation.
        """
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue

            normalized = name.casefold()

            # Defensively search across archived records as well.
            others = self.with_context(active_test=False).search([("id", "!=", record.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "The attribute name '%(name)s' already exists. "
                            "Please use a unique name (comparison ignores case and surrounding spaces).",
                            name=name,
                        )
                    )

            # Also guard against duplicates within the same recordset being validated.
            duplicates_in_batch = self.filtered(
                lambda r, current=record, normalized=normalized: (
                    r.id != current.id
                    and (r.name or "").strip().casefold() == normalized
                )
            )
            if duplicates_in_batch:
                raise UserError(
                    _(
                        "The attribute name '%(name)s' is duplicated in the same operation. "
                        "Please use a unique name (comparison ignores case and surrounding spaces).",
                        name=name,
                    )
                )
