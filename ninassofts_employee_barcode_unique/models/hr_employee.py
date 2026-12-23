from odoo import _, api, models
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    @api.constrains("barcode")
    def _check_unique_employee_barcode(self):
        checked = self.filtered(lambda emp: (emp.barcode or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility; no sensitive
        # data is exposed beyond the conflicting employee display name.
        all_employees = self.sudo().with_context(active_test=False).search(
            [("barcode", "!=", False)]
        )
        for employee in checked:
            barcode = (employee.barcode or "").strip()
            duplicates = all_employees.filtered(
                lambda e, eid=employee.id, b=barcode: (
                    e.id != eid and (e.barcode or "").strip() == b
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The employee badge barcode '%(barcode)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique barcode.",
                    barcode=barcode,
                    names=names,
                    more=more,
                ))
