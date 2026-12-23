from odoo import _, api, models
from odoo.exceptions import UserError


class UtmMedium(models.Model):
    _inherit = "utm.medium"

    @api.model_create_multi
    def create(self, vals_list):
        seen = set()
        for vals in vals_list:
            name = vals.get("name")
            if isinstance(name, str):
                normalized = name.strip()
                if normalized:
                    key = normalized.casefold()
                    if key in seen:
                        raise UserError(
                            _(
                                "The UTM medium name '%(name)s' is duplicated in the same request. "
                                "Please use a unique name.",
                                name=normalized,
                            )
                        )
                    self._raise_if_duplicate_medium_name(normalized)
                    vals["name"] = normalized
                    seen.add(key)
        return super().create(vals_list)

    def write(self, vals):
        if "name" in vals:
            name = vals.get("name")
            if isinstance(name, str):
                normalized = name.strip()
                vals["name"] = normalized
                if normalized:
                    if len(self) > 1:
                        raise UserError(
                            _(
                                "You cannot set the same UTM medium name '%(name)s' on multiple records. "
                                "Please use a unique name.",
                                name=normalized,
                            )
                        )
                    for record in self:
                        record._raise_if_duplicate_medium_name(
                            normalized, exclude_ids=record.ids
                        )
        return super().write(vals)

    @api.constrains("name")
    def _check_unique_medium_name(self):
        for medium in self:
            name = (medium.name or "").strip()
            if not name:
                continue
            medium._raise_if_duplicate_medium_name(name, exclude_ids=medium.ids)

    def _raise_if_duplicate_medium_name(self, name, exclude_ids=None):
        """Raise a friendly UserError when a duplicate UTM medium name exists.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        The search uses active_test=False to include archived records defensively.
        """
        normalized = (name or "").strip()
        if not normalized:
            return
        domain = [("name", "=ilike", normalized)]
        if exclude_ids:
            domain.append(("id", "not in", list(exclude_ids)))
        # sudo() is used only to ensure the duplicate check sees all records
        # (including archived/inaccessible ones) so we can always show a friendly
        # error instead of hitting the core SQL unique constraint.
        candidates = self.with_context(active_test=False).sudo().search(domain)
        for candidate in candidates:
            existing_name = (candidate.name or "").strip()
            if existing_name.casefold() == normalized.casefold():
                raise UserError(
                    _(
                        "The UTM medium name '%(name)s' already exists "
                        "(case-insensitive match with '%(existing)s'). "
                        "Please use a unique name.",
                        name=normalized,
                        existing=candidate.name or existing_name,
                    )
                )
