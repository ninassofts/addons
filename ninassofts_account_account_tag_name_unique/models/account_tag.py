# -*- coding: utf-8 -*-
from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class AccountTag(models.Model):
    _inherit = "account.account.tag"

    @api.constrains("name")
    def _check_name_unique(self):
        """Garantit l'unicité du nom du tag comptable.

        Le nom est comparé après suppression des espaces en début/fin et de
        façon insensible à la casse. Les noms vides sont ignorés.
        La recherche inclut les tags archivés (active_test=False) pour
        empêcher le recréation d'un doublon depuis un tag archivé.

        Contrainte Python uniquement : aucune contrainte SQL unique n'est
        ajoutée à l'installation (le core gère déjà unique(name, company_id)).
        """
        # Noms normalisés des tags du lot courant (trim + lower), vides exclus.
        normalized_by_tag = {}
        seen_norms = set()
        for tag in self:
            name = (tag.name or "").strip()
            if not name:
                continue
            norm = name.lower()
            if norm in seen_norms:
                raise UserError(
                    _("Le nom de tag comptable '%(name)s' est présent plusieurs fois dans le même lot. "
                      "Les noms de tags doivent être uniques (insensible à la casse, espaces ignorés).",
                      name=tag.name)
                )
            seen_norms.add(norm)
            normalized_by_tag[tag] = norm

        if not normalized_by_tag:
            return

        current_ids = set(self.ids)
        # Tous les autres tags existants, y compris archivés (un seul search, pas de N+1).
        others = self.with_context(active_test=False).search(
            [("id", "not in", list(current_ids))]
        )
        existing_normalized = {
            (other.name or "").strip().lower() for other in others if other.name
        }

        for tag, norm in normalized_by_tag.items():
            if norm in existing_normalized:
                raise UserError(
                    _("Le nom de tag comptable '%(name)s' existe déjà. "
                      "Les noms de tags doivent être uniques (insensible à la casse, espaces en début/fin ignorés).",
                      name=tag.name)
                )
