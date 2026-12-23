from odoo import api, models, _
from odoo.exceptions import UserError


class ProjectProject(models.Model):
    _inherit = "project.project"

    @api.constrains("name")
    def _check_unique_project_name(self):
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue
            domain = [
                ("id", "!=", record.id),
                ("name", "=ilike", name),
            ]
            if "company_id" in self._fields:
                if record.company_id:
                    domain.append(("company_id", "in", [record.company_id.id, False]))
                else:
                    domain.append(("company_id", "=", False))
            others = self.with_context(active_test=False).sudo().search(domain, limit=1)
            if others:
                raise UserError(
                    _("The project name '%(name)s' already exists (same name, case-insensitive). Please use a unique name.", name=name)
                )
