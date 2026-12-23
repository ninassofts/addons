from odoo import _, api, models
from odoo.exceptions import UserError


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    @api.constrains("code")
    def _check_unique_warehouse_code(self):
        checked = self.filtered(lambda warehouse: (warehouse.code or "").strip())
        if not checked:
            return
        # Search across companies and archived records defensively: warehouse
        # short names (codes) are used in routes/sequences and duplicates can
        # conflict globally. sudo() is only used to detect duplicates outside
        # the current user's company visibility; no sensitive data is exposed
        # beyond the conflicting warehouse display name in the error.
        all_warehouses = self.sudo().with_context(active_test=False).search(
            [("code", "!=", False)]
        )
        for warehouse in checked:
            code_norm = (warehouse.code or "").strip().lower()
            duplicates = all_warehouses.filtered(
                lambda wh, wid=warehouse.id, cn=code_norm: (
                    wh.id != wid and (wh.code or "").strip().lower() == cn
                )
            )
            if duplicates:
                duplicate = duplicates[:1]
                raise UserError(
                    _(
                        "The warehouse short name '%(code)s' is already used by "
                        "warehouse '%(other)s'. Please choose a unique short name.",
                        code=(warehouse.code or "").strip(),
                        other=duplicate.display_name,
                    )
                )
