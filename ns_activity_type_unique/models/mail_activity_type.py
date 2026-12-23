from odoo import _, api, models
from odoo.exceptions import UserError


class MailActivityType(models.Model):
    _inherit = "mail.activity.type"

    @api.constrains("name")
    def _check_unique_activity_type_name(self):
        """Block duplicate activity type names (trimmed, case-insensitive).

        Activity types are a small table, so we compare in Python to normalize
        whitespace/case reliably. Search includes archived records
        (active_test=False) to avoid duplicates hidden by archiving.
        """
        # Single fetch for the whole batch (small table).
        all_types = self.with_context(active_test=False).search([])
        names_by_id = {
            activity_type.id: (activity_type.name or "").strip().lower()
            for activity_type in all_types
        }
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            name_lower = name.lower()
            for other_id, other_name_lower in names_by_id.items():
                if other_id == rec.id or not other_name_lower:
                    continue
                if other_name_lower == name_lower:
                    raise UserError(
                        _(
                            "An activity type named '%(name)s' already exists. "
                            "Please choose a unique name.",
                            name=name,
                        )
                    )
