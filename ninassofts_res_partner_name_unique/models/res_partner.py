# -*- coding: utf-8 -*-
# Part of SinasSofts. See LICENSE file for full copyright and licensing details.

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.constrains("name")
    def _check_name_unique(self):
        """Garantit l'unicité du nom de partenaire.

        Règle : comparaison après trim et insensible à la casse.
        - Les noms vides (None / chaîne vide / blancs uniquement) sont ignorés.
        - La recherche porte également sur les partenaires archivés
          (active_test=False), afin qu'un doublon ne puisse être recréé en
          désactivant l'original.
        - sudo() est utilisé car l'unicité est une règle métier qui doit
          s'appliquer même sur des enregistrements non lisibles par
          l'utilisateur courant ; elle ne lève qu'une restriction (UserError),
          jamais de privilège d'écriture.
        """
        for partner in self:
            name = (partner.name or "").strip()
            if not name:
                continue

            candidates = (
                self.sudo()
                .with_context(active_test=False)
                .search(
                    [
                        ("name", "ilike", name),
                        ("id", "!=", partner.id),
                    ]
                )
            )
            for candidate in candidates:
                if (candidate.name or "").strip().lower() == name.lower():
                    raise UserError(
                        _("Un partenaire portant ce nom existe déjà : '%s'.")
                        % name
                    )
        return True
