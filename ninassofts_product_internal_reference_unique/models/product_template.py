from odoo import api, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.constrains("default_code")
    def _check_default_code_unique(self):
        """Block duplicate internal references (default_code).

        Implemented as a Python constraint (not SQL) so existing databases that
        already contain duplicates can still install the module.
        Comparison: exact match on the trimmed value; empty values are ignored.
        """
        if "default_code" not in self._fields:
            return
        for template in self:
            code = (template.default_code or "").strip()
            if not code:
                continue
            # Coarse filter for performance, then exact trimmed case-sensitive match in Python.
            # Use 'ilike' (contains) so space-padded stored values are also caught.
            candidates = self.with_context(active_test=False).search(
                [
                    ("id", "!=", template.id),
                    ("default_code", "ilike", code),
                ]
            )
            duplicates = candidates.filtered(
                lambda t, code=code: (t.default_code or "").strip() == code
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                if len(duplicates) > 3:
                    names = "%s, ..." % names
                raise ValidationError(
                    self.env._(
                        "The Internal Reference '%(code)s' is already used by another "
                        "product: %(names)s. Please use a unique internal reference.",
                        code=code,
                        names=names,
                    )
                )
