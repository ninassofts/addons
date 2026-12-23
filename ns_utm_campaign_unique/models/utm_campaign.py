from odoo import _, api, models
from odoo.exceptions import ValidationError


class UtmCampaign(models.Model):
    _inherit = "utm.campaign"

    @api.constrains("name")
    def _check_unique_campaign_name_case_insensitive(self):
        """Prevent duplicate campaign identifiers (trimmed, case-insensitive).

        This is a Python-only constraint (no SQL unique added by this module) so
        databases with existing duplicates can still install the module.
        Archived campaigns are included defensively.
        """
        to_check = self.filtered(lambda rec: (rec.name or "").strip())
        if not to_check:
            return

        # Single query for the batch: include archived campaigns defensively.
        others = self.with_context(active_test=False).search([
            ("id", "not in", to_check.ids),
            ("name", "!=", False),
        ])
        existing = {}
        for other in others:
            key = (other.name or "").strip().casefold()
            # Keep the first match for the error message.
            if key and key not in existing:
                existing[key] = other

        seen = {}
        for rec in to_check:
            key = (rec.name or "").strip().casefold()
            if not key:
                continue
            duplicate = existing.get(key) or seen.get(key)
            if duplicate:
                raise ValidationError(_(
                    "The campaign name '%(name)s' is already used by campaign '%(existing)s'. "
                    "Please choose a unique name (comparison ignores case and extra spaces).",
                    name=rec.name.strip(),
                    existing=duplicate.display_name,
                ))
            seen[key] = rec
