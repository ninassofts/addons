from odoo import _, api, models
from odoo.exceptions import UserError


class PosCategory(models.Model):
    _inherit = "pos.category"

    @api.constrains("name", "parent_id")
    def _check_unique_category_name_per_parent(self):
        """Prevent duplicate POS category names under the same parent.

        No SQL unique constraint is added on purpose: existing databases may
        already contain duplicates and the module must remain installable.
        """
        for category in self:
            name = (category.name or "").strip()
            if not name:
                continue

            # Search across archived records defensively (active_test=False).
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", category.id),
                ("parent_id", "=", category.parent_id.id),
            ])

            name_key = name.casefold()
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_key:
                    parent_label = (
                        category.parent_id.display_name
                        if category.parent_id
                        else _("Root")
                    )
                    raise UserError(_(
                        "A POS category named \"%(name)s\" already exists under "
                        "\"%(parent)s\". Please choose a different name.",
                        name=name,
                        parent=parent_label,
                    ))
