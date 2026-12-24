from odoo import api, models
from odoo.exceptions import UserError


class ProductPublicCategory(models.Model):
    _inherit = "product.public.category"

    @api.constrains("name", "parent_id")
    def _check_unique_public_category_name(self):
        """Block duplicate public category names under the same parent.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        The search is performed with active_test=False defensively.
        No SQL unique constraint is used to avoid installation failures on
        databases that already contain duplicates.
        """
        for category in self:
            name = (category.name or "").strip()
            if not name:
                continue
            name_key = name.casefold()
            parent_id = category.parent_id.id
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", category.id),
                ("parent_id", "=", parent_id),
            ])
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_key:
                    parent_label = category.parent_id.display_name or self.env._("Root")
                    raise UserError(
                        self.env._(
                            "A public eCommerce category named '%(name)s' already exists "
                            "under '%(parent)s'. Please use a unique name within the same parent.",
                            name=name,
                            parent=parent_label,
                        )
                    )
