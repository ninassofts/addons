from odoo import api, models
from odoo.exceptions import UserError


class StockPackageType(models.Model):
    _inherit = "stock.package.type"

    @api.constrains("name", "company_id")
    def _check_unique_package_type_name(self):
        for package_type in self:
            name = (package_type.name or "").strip()
            if not name:
                continue

            company = package_type.company_id if "company_id" in package_type._fields else False
            company_id = company.id if company else False
            name_norm = name.casefold()

            # Defensively search across archived records as well.
            domain = [("id", "!=", package_type.id)]
            if company_id:
                domain.append(("company_id", "=", company_id))
            else:
                domain.append(("company_id", "=", False))

            candidates = self.with_context(active_test=False).search(domain)
            duplicate = candidates.filtered(
                lambda candidate: ((candidate.name or "").strip().casefold() == name_norm)
            )[:1]
            if duplicate:
                company_label = company.display_name if company else self.env._("no company")
                raise UserError(
                    self.env._(
                        "A package type named '%(name)s' already exists for %(company)s. "
                        "Please use a unique name.",
                        name=name,
                        company=company_label,
                    )
                )
