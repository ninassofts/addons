from odoo import _, api, models
from odoo.exceptions import UserError


class UtmTag(models.Model):
    _inherit = "utm.tag"

    @api.constrains("name")
    def _check_unique_tag_name(self):
        """Block duplicate UTM tag names (trimmed, case-insensitive).

        The check is done in Python only (no SQL unique at install) to avoid
        blocking installation on databases that already contain duplicates.
        We search with active_test=False defensively, even though utm.tag has
        no active field in standard Odoo.
        """
        seen = {}
        for tag in self:
            name = (tag.name or "").strip()
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                raise UserError(
                    _(
                        "A UTM tag named '%(name)s' already exists. "
                        "Tag names must be unique (case-insensitive, ignoring surrounding spaces).",
                        name=name,
                    )
                )
            seen[key] = tag

            # Broad ilike fetch (substring, case-insensitive) then exact normalized
            # comparison in Python. This also catches names stored with surrounding
            # spaces, which "=ilike" exact match would miss.
            candidates = self.with_context(active_test=False).search([
                ("id", "not in", self.ids),
                ("name", "ilike", name),
            ])
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name.casefold() == key:
                    raise UserError(
                        _(
                            "A UTM tag named '%(name)s' already exists. "
                            "Tag names must be unique (case-insensitive, ignoring surrounding spaces).",
                            name=other_name or name,
                        )
                    )
