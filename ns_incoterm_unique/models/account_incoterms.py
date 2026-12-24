from odoo import _, api, models
from odoo.exceptions import UserError


class AccountIncoterms(models.Model):
    _inherit = "account.incoterms"

    @api.constrains("name")
    def _check_unique_incoterm_name(self):
        """Prevent duplicate incoterm names (trimmed, case-insensitive).

        Searches across archived records (active_test=False) to avoid
        duplicates being hidden by the active flag. Empty names are ignored
        (the field is required by core, but we stay defensive).
        """
        for incoterm in self:
            name = (incoterm.name or "").strip()
            if not name:
                continue
            others = self.with_context(active_test=False).search(
                [("id", "!=", incoterm.id)]
            )
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name.casefold():
                    raise UserError(
                        _(
                            "The incoterm name '%(name)s' already exists "
                            "(matches existing '%(existing)s'). "
                            "Please use a unique name.",
                            name=name,
                            existing=other_name,
                        )
                    )
