from odoo import _, api, models
from odoo.exceptions import ValidationError


class ProjectTags(models.Model):
    _inherit = "project.tags"

    @api.constrains("name")
    def _check_unique_tag_name(self):
        for tag in self:
            name = (tag.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            # Check duplicates within the same batch (create/write multi-record).
            batch_duplicates = self.filtered(
                lambda t, current=tag, normalized_name=normalized: t.id != current.id
                and (t.name or "").strip().casefold() == normalized_name
            )
            if batch_duplicates:
                raise ValidationError(
                    _(
                        "A project tag named '%(name)s' already exists. "
                        "Tag names must be unique (case-insensitive, ignoring extra spaces).",
                        name=name,
                    )
                )
            # Search across archived records defensively (active_test=False).
            others = self.with_context(active_test=False).search(
                [
                    ("id", "not in", self.ids),
                    ("name", "=ilike", name),
                ]
            )
            duplicates = others.filtered(
                lambda t, normalized_name=normalized: (t.name or "").strip().casefold()
                == normalized_name
            )
            if duplicates:
                raise ValidationError(
                    _(
                        "A project tag named '%(name)s' already exists. "
                        "Tag names must be unique (case-insensitive, ignoring extra spaces).",
                        name=name,
                    )
                )
