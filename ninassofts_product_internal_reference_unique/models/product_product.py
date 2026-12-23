from odoo import api, models
from odoo.exceptions import ValidationError


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.constrains("default_code")
    def _check_default_code_unique(self):
        """Block duplicate internal references (default_code) on variants.

        Defensive constraint: in standard Odoo 18 default_code is related to the
        template, but this guard ensures duplicates are blocked even when the field
        is stored directly on product.product.
        Implemented as a Python constraint (not SQL) to allow installation on
        databases that already contain duplicates.
        Comparison: exact match on the trimmed value; empty values are ignored.
        """
        if "default_code" not in self._fields:
            return
        for product in self:
            code = (product.default_code or "").strip()
            if not code:
                continue
            # Coarse filter for performance, then exact trimmed case-sensitive match in Python.
            # Use 'ilike' (contains) so space-padded stored values are also caught.
            candidates = self.with_context(active_test=False).search(
                [
                    ("id", "!=", product.id),
                    ("default_code", "ilike", code),
                ]
            )
            duplicates = candidates.filtered(
                lambda p, code=code: (p.default_code or "").strip() == code
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                if len(duplicates) > 3:
                    names = "%s, ..." % names
                raise ValidationError(
                    self.env._(
                        "The Internal Reference '%(code)s' is already used by another "
                        "product variant: %(names)s. Please use a unique internal reference.",
                        code=code,
                        names=names,
                    )
                )
