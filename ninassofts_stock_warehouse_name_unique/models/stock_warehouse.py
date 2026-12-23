from odoo import _, api, models
from odoo.exceptions import UserError


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    @api.constrains("name")
    def _check_unique_warehouse_name(self):
        """Ensure warehouse names are unique.

        Core stock already enforces a SQL ``unique(name, company_id)`` at
        install. This module deliberately does NOT add a SQL unique constraint:
        it adds a Python constraint that goes further by being cross-company,
        ignoring empty names, and comparing trimmed values case-insensitively.

        The search is done with ``active_test=False`` so archived warehouses
        are taken into account defensively: a name must be unique even against
        archived records.

        ``sudo()`` is used only to detect duplicates outside the current
        company visibility; no sensitive data is exposed beyond the conflicting
        warehouse name in the error message.
        """
        checked = self.filtered(
            lambda warehouse: bool((warehouse.name or "").strip())
        )
        if not checked:
            return
        all_warehouses = self.sudo().with_context(active_test=False).search(
            [("name", "!=", False)]
        )
        for warehouse in checked:
            name_norm = (warehouse.name or "").strip().lower()
            duplicates = all_warehouses.filtered(
                lambda wh, wid=warehouse.id, nn=name_norm: (
                    wh.id != wid
                    and bool((wh.name or "").strip())
                    and (wh.name or "").strip().lower() == nn
                )
            )
            if duplicates:
                duplicate = duplicates[:1]
                raise UserError(
                    _(
                        "The warehouse name '%(name)s' is already used by "
                        "warehouse '%(other)s'. Please choose a unique "
                        "warehouse name.",
                        name=(warehouse.name or "").strip(),
                        other=duplicate.display_name,
                    )
                )
