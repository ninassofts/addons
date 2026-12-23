from odoo import api, models, _
from odoo.exceptions import UserError


class HrDepartment(models.Model):
    _inherit = "hr.department"

    @api.constrains("name")
    def _check_unique_department_name(self):
        """Garantit l'unicité du nom du département.

        La comparaison est trimmée et insensible à la casse. Les noms vides
        (après trim) sont ignorés. Les départements archivés sont pris en
        compte (active_test=False) pour éviter de recréer un nom déjà utilisé.
        Aucune contrainte SQL unique n'est ajoutée à l'installation.
        """
        for department in self:
            name = (department.name or "").strip()
            if not name:
                continue
            candidates = self.env["hr.department"].with_context(
                active_test=False
            ).search([("id", "!=", department.id), ("name", "ilike", name)])
            for candidate in candidates:
                if (candidate.name or "").strip().lower() == name.lower():
                    raise UserError(
                        _(
                            "Le nom de département « %(name)s » est déjà utilisé. "
                            "Les noms de départements doivent être uniques, "
                            "quelle que soit la casse.",
                            name=name,
                        )
                    )
