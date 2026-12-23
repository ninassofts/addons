from odoo import _, api, models
from odoo.exceptions import ValidationError


class UtmSource(models.Model):
    _inherit = "utm.source"

    @api.constrains("name")
    def _check_unique_name_case_insensitive(self):
        for source in self:
            name = (source.name or "").strip()
            if not name:
                continue
            # Search across archived records defensively (active_test=False).
            # Comparison is trimmed + case-insensitive in Python to avoid any
            # SQL unique constraint at install time and to handle existing data safely.
            name_folded = name.casefold()
            others = self.with_context(active_test=False).search([("id", "!=", source.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_folded:
                    raise ValidationError(
                        _(
                            "The UTM source name '%(name)s' already exists "
                            "(case-insensitive match with '%(existing)s'). "
                            "Please use a unique source name.",
                            name=source.name.strip(),
                            existing=other.name,
                        )
                    )
