from odoo import _, api, models
from odoo.exceptions import UserError


class CrmStage(models.Model):
    _inherit = "crm.stage"

    @api.constrains("name", "team_id")
    def _check_unique_stage_name(self):
        for stage in self:
            name = (stage.name or "").strip()
            if not name:
                continue
            domain = [
                ("id", "!=", stage.id),
                ("team_id", "=", stage.team_id.id or False),
            ]
            # Defensive: include archived records if the model uses an active flag.
            candidates = self.with_context(active_test=False).search(domain)
            name_folded = name.casefold()
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_folded:
                    team_label = (
                        stage.team_id.display_name if stage.team_id else _("No Sales Team")
                    )
                    raise UserError(
                        _(
                            "The stage name '%(name)s' is already used for the sales team "
                            "'%(team)s'. Please choose a different name.",
                            name=name,
                            team=team_label,
                        )
                    )
