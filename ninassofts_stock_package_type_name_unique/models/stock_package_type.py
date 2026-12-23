from odoo import _, api, models
from odoo.exceptions import UserError


class StockPackageType(models.Model):
    _inherit = "stock.package.type"

    @api.constrains("name")
    def _check_name_unique_case_insensitive(self):
        """Prevent duplicate package type names.

        The check is case-insensitive and ignores leading/trailing spaces.
        Empty names are ignored. We intentionally use a Python constraint
        (no SQL unique constraint) to avoid installation failures on databases
        that already contain duplicates.
        """
        # Validate duplicates within the same write/create batch first.
        normalized = {}
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            key = name.casefold()
            if key in normalized:
                raise UserError(
                    _(
                        "A package type named '%(name)s' already exists. "
                        "Please choose a unique name.",
                        name=(normalized[key].name or "").strip() or name,
                    )
                )
            normalized[key] = rec

        if not normalized:
            return

        # Search across archived records defensively (active_test=False).
        candidates = self.with_context(active_test=False).search(
            [("id", "not in", self.ids), ("name", "!=", False)]
        )
        for candidate in candidates:
            cand_name = (candidate.name or "").strip()
            if not cand_name:
                continue
            key = cand_name.casefold()
            if key in normalized:
                raise UserError(
                    _(
                        "A package type named '%(name)s' already exists. "
                        "Please choose a unique name.",
                        name=cand_name,
                    )
                )
