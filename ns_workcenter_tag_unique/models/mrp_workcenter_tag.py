from odoo import _, api, models
from odoo.exceptions import UserError


class MrpWorkcenterTag(models.Model):
    _inherit = "mrp.workcenter.tag"

    @api.constrains("name")
    def _check_name_unique_case_insensitive(self):
        """Prevent duplicate tag names (trimmed, case-insensitive).

        Python-only constraint on purpose: no SQL unique at install so existing
        databases with legacy duplicates are not blocked during module install.
        """
        for tag in self:
            name = (tag.name or "").strip()
            if not name:
                # Ignore empty values defensively; core field is required.
                continue
            # Search across archived records defensively (active_test=False).
            candidates = self.with_context(active_test=False).search([("id", "!=", tag.id)])
            name_folded = name.casefold()
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_folded:
                    raise UserError(
                        _(
                            "A work center tag named '%(name)s' already exists "
                            "(matches existing tag '%(existing)s'). "
                            "Tag names must be unique, ignoring case and surrounding spaces.",
                            name=name,
                            existing=(other.name or "").strip(),
                        )
                    )
