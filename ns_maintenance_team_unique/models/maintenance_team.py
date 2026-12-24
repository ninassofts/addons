from odoo import _, api, models
from odoo.exceptions import UserError


class MaintenanceTeam(models.Model):
    _inherit = "maintenance.team"

    @api.constrains("name", "company_id")
    def _check_maintenance_team_name_unique(self):
        for team in self:
            name = (team.name or "").strip()
            if not name:
                continue

            domain = [("id", "!=", team.id)]
            if team.company_id:
                domain += [
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", team.company_id.id),
                ]

            # Search across archived teams defensively (active_test=False).
            candidates = self.with_context(active_test=False).search(domain)
            name_key = name.casefold()
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "A maintenance team named '%(name)s' already exists "
                            "for the same company scope. Please use a unique name.",
                            name=name,
                        )
                    )
