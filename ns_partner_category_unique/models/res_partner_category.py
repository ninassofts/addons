from odoo import _, api, models
from odoo.exceptions import UserError


class ResPartnerCategory(models.Model):
    _inherit = "res.partner.category"

    @api.constrains("name")
    def _check_unique_tag_name(self):
        """Prevent duplicate tag names (global, case-insensitive, trimmed).

        V1 is intentionally global (not scoped by parent_id) and implemented as a
        Python constraint only, so existing databases with duplicates can still
        install/upgrade the module. We search with active_test=False to also
        catch archived tags.
        """
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                # Ignore empty values defensively; base field is required.
                continue

            name_norm = name.casefold()
            # Broad search (active_test=False) to include archived categories.
            # We filter in Python to enforce trimmed + case-insensitive comparison
            # even when stored values contain surrounding spaces.
            # sudo() is used only for this existence check so uniqueness cannot be
            # bypassed due to record-rule visibility; no data is exposed.
            others = self.sudo().with_context(active_test=False).search([("id", "!=", rec.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_norm:
                    raise UserError(
                        _(
                            "A contact tag named '%(name)s' already exists. "
                            "Tag names must be unique (case-insensitive, ignoring extra spaces). "
                            "Please choose a different name.",
                            name=name,
                        )
                    )
