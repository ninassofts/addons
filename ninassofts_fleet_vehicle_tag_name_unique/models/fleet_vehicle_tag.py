from odoo import _, api, models
from odoo.exceptions import ValidationError


class FleetVehicleTag(models.Model):
    _inherit = "fleet.vehicle.tag"

    @api.constrains("name")
    def _check_name_unique_case_insensitive(self):
        """Prevent duplicate tag names (trimmed, case-insensitive).

        The check is performed in Python (no SQL unique constraint at install)
        to avoid breaking databases that already contain duplicates. Archived
        tags are included defensively via active_test=False.
        """
        to_check = self.filtered(lambda t: (t.name or "").strip())
        if not to_check:
            return

        # Detect duplicates inside the same batch (create/write on multiple records).
        seen = {}
        for tag in to_check:
            name_norm = (tag.name or "").strip().casefold()
            if name_norm in seen:
                raise ValidationError(
                    _(
                        "A vehicle tag named '%(name)s' already exists. "
                        "Tag names must be unique (case-insensitive).",
                        name=(tag.name or "").strip(),
                    )
                )
            seen[name_norm] = tag

        # Check against existing records, including archived ones.
        candidates = self.with_context(active_test=False).search(
            [("id", "not in", self.ids)]
        )
        existing = {}
        for candidate in candidates:
            candidate_name = (candidate.name or "").strip()
            if candidate_name:
                existing.setdefault(candidate_name.casefold(), candidate)

        for tag in to_check:
            name_norm = (tag.name or "").strip().casefold()
            if name_norm in existing:
                raise ValidationError(
                    _(
                        "A vehicle tag named '%(name)s' already exists. "
                        "Tag names must be unique (case-insensitive).",
                        name=(tag.name or "").strip(),
                    )
                )
