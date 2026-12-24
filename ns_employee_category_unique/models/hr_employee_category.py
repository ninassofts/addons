from odoo import _, api, models
from odoo.exceptions import UserError


class HrEmployeeCategory(models.Model):
    _inherit = "hr.employee.category"

    @api.constrains("name")
    def _check_name_unique_ninassofts(self):
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            name_fold = name.casefold()
            # Defensive: search across archived records too (active_test=False).
            # Python-only constraint by design (no SQL unique at install) to avoid
            # blocking installs on databases that already contain duplicates.
            others = self.with_context(active_test=False).search([("id", "!=", rec.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_fold:
                    raise UserError(
                        _(
                            "The employee tag name '%s' already exists (matches '%s'). "
                            "Please choose a unique tag name."
                        )
                        % (name, (other.name or "").strip())
                    )
