from odoo import _, api, models
from odoo.exceptions import UserError


class MaintenanceEquipmentCategory(models.Model):
    _inherit = "maintenance.equipment.category"

    @api.constrains("name", "company_id")
    def _check_unique_equipment_category_name(self):
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            domain = [("id", "!=", rec.id)]
            if rec.company_id:
                domain.append(("company_id", "=", rec.company_id.id))
            else:
                domain.append(("company_id", "=", False))
            others = self.with_context(active_test=False).sudo().search(domain)
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "An equipment category named '%(name)s' already exists"
                            "%(company)s. Please use a unique name (case and surrounding spaces are ignored).",
                            name=other.name,
                            company=(
                                f" for company '{rec.company_id.display_name}'"
                                if rec.company_id
                                else ""
                            ),
                        )
                    )
