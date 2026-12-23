from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.translate import _


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    @api.constrains("name")
    def _check_name_unique(self):
        """Verifie l'unicite du nom du type d'operation de stock.

        - Ignore les noms vides ou blancs uniquement.
        - Comparaison insensible a la casse apres trim.
        - Recherche inclut les enregistrements archives (active_test=False).
        - Exclut l'enregistrement en cours (modification sans changement de nom).
        - sudo() : la contrainte doit s'appliquer a l'integralite des enregistrements,
          independamment des droits d'acces de l'utilisateur courant.
        """
        for record in self:
            name = (record.name or "").strip()
            if not name:
                continue
            duplicates = (
                self.env["stock.picking.type"]
                .sudo()
                .with_context(active_test=False)
                .search([("name", "=ilike", name), ("id", "!=", record.id)])
            )
            if duplicates:
                raise UserError(
                    _("Le nom de type d'operation '%(name)s' est deja utilise.", name=name)
                )
