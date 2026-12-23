from odoo import _, api, models
from odoo.exceptions import UserError


class StockRoute(models.Model):
    _inherit = "stock.route"

    @api.constrains("name")
    def _check_unique_route_name(self):
        """Prevent duplicate route names (trimmed, case-insensitive).

        The check includes archived routes (``active_test=False``) to avoid
        conflicts when reactivating records. No SQL unique constraint is used so
        existing databases with legacy duplicates can still install the module.
        """
        to_check = self.filtered(lambda route: (route.name or "").strip())
        if not to_check:
            return

        # Detect duplicates within the same create/write batch.
        seen = set()
        for route in to_check:
            normalized = (route.name or "").strip().casefold()
            if normalized in seen:
                raise UserError(
                    _(
                        "The route name \"%(name)s\" is already used. "
                        "Please choose a unique route name.",
                        name=(route.name or "").strip(),
                    )
                )
            seen.add(normalized)

        # Compare against all other routes, including archived ones.
        others = self.with_context(active_test=False).search([("id", "not in", self.ids)])
        existing = set()
        for other in others:
            other_name = (other.name or "").strip()
            if other_name:
                existing.add(other_name.casefold())

        for route in to_check:
            normalized = (route.name or "").strip().casefold()
            if normalized in existing:
                raise UserError(
                    _(
                        "The route name \"%(name)s\" is already used by another route. "
                        "Please choose a unique route name.",
                        name=(route.name or "").strip(),
                    )
                )
