from odoo import _, api, models
from odoo.exceptions import UserError


class ProjectMilestone(models.Model):
    _inherit = "project.milestone"

    @api.constrains("name", "project_id")
    def _check_unique_milestone_name_per_project(self):
        for rec in self:
            name = (rec.name or "").strip()
            if not name or not rec.project_id:
                continue
            normalized = name.casefold()
            others = self.with_context(active_test=False).sudo().search(
                [("id", "!=", rec.id), ("project_id", "=", rec.project_id.id)]
            )
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "A milestone named '%(name)s' already exists in project '%(project)s'. "
                            "Please use a unique name (case and surrounding spaces are ignored).",
                            name=other.name,
                            project=rec.project_id.display_name,
                        )
                    )
