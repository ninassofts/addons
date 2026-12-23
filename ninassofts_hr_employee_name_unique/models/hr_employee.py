# -*- coding: utf-8 -*-
from odoo import models, api, _
from odoo.exceptions import UserError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    @api.constrains("name")
    def _check_name_unique(self):
        """Garantit l'unicité du nom de l'employé.

        La comparaison est réalisée sur le nom trimmé, insensible à la
        casse. Les noms vides sont ignorés. La recherche porte également
        sur les employés archivés (active_test=False) pour éviter de
        recréer un doublon sur un employé désactivé.

        Aucune contrainte SQL d'unicité n'est ajoutée à l'installation
        (les doublons existants sont gérés en Python uniquement, voir PRD).
        """
        for employee in self:
            name = (employee.name or "").strip()
            if not name:
                continue
            duplicate = self.with_context(active_test=False).search(
                [
                    ("id", "!=", employee.id),
                    ("name", "=ilike", name),
                ],
                limit=1,
            )
            if duplicate:
                raise UserError(
                    _(
                        "Un employé portant le nom '%(name)s' existe déjà. "
                        "Le nom de l'employé doit être unique."
                    )
                    % {"name": name}
                )
