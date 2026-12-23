# -*- coding: utf-8 -*-
"""Contrainte d'unicité du nom des emplacements de stock."""

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class StockLocation(models.Model):
    _inherit = "stock.location"

    @api.constrains("name")
    def _check_name_unique(self):
        """Vérifie que le nom de l'emplacement est unique.

        La comparaison est :
        - insensible à la casse,
        - insensible aux espaces de début/fin (trim),
        - étendue aux emplacements archivés (active_test = False).

        Les noms vides ou uniquement composés d'espaces sont ignorés.
        """
        for location in self:
            name = (location.name or "").strip()
            if not name:
                continue
            target = name.lower()
            domain = [
                ("id", "!=", location.id),
                ("name", "ilike", name),
            ]
            others = self.with_context(active_test=False).search(domain)
            for other in others:
                if (other.name or "").strip().lower() == target:
                    raise UserError(
                        _(
                            "Le nom d'emplacement '%(name)s' est déjà utilisé. "
                            "Les noms d'emplacements doivent être uniques, "
                            "quelle que soit la casse ou les espaces autour.",
                            name=location.name,
                        )
                    )
