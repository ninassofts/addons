from odoo import _, api, models
from odoo.exceptions import UserError


class ProductRemoval(models.Model):
    _inherit = "product.removal"

    @api.constrains("name")
    def _check_unique_removal_name(self):
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue
            # Global uniqueness: product.removal has no company_id in Odoo 18.0 core.
            # Search defensively across archived records if the model becomes active-aware.
            others = self.env["product.removal"].with_context(active_test=False).search(
                [("id", "!=", record.id)]
            )
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name.casefold():
                    raise UserError(
                        _(
                            "A removal strategy named '%(name)s' already exists. "
                            "Please use a unique name.",
                            name=(name),
                        )
                    )
