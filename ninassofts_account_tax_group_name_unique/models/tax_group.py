# -*- coding: utf-8 -*-
"""Contrainte d'unicité du nom des groupes de taxes.

Rend le nom de ``account.tax.group`` unique par société :
- comparaison insensible à la casse, après trim des espaces,
- noms vides ignorés,
- enregistrements archivés pris en compte (active_test=False),
- contrainte Python uniquement (aucune contrainte SQL à l'installation).
"""

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class AccountTaxGroup(models.Model):
    _inherit = "account.tax.group"

    @api.constrains("name", "company_id")
    def _check_name_unique(self):
        """Vérifie l'unicité du nom du groupe de taxes par société.

        La recherche porte sur tous les enregistrements de la société,
        archivés compris, afin qu'un nom ne puisse pas être réutilisé en
        réactivant un groupe archivé.
        """
        TaxGroup = self.env["account.tax.group"].with_context(active_test=False)

        # Regroupe les enregistrements à valider par société pour éviter toute
        # recherche ORM à l'intérieur d'une boucle (pas de search dans une boucle).
        by_company = {}
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue
            by_company.setdefault(record.company_id.id, []).append(
                (record, name.lower())
            )

        for company_id, items in by_company.items():
            others = TaxGroup.search([("company_id", "=", company_id)])
            others_keys = [
                (o.id, (o.name or "").strip().lower()) for o in others
            ]
            for record, key in items:
                for other_id, other_key in others_keys:
                    if other_id != record.id and other_key == key:
                        raise UserError(
                            _(
                                "Le nom du groupe de taxes « %(name)s » existe déjà pour cette société. "
                                "Les noms de groupes de taxes doivent être uniques, quelle que soit la casse "
                                "ou les espaces autour du nom."
                            )
                            % {"name": (record.name or "").strip()}
                        )
