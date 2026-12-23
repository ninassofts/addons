from odoo import _, api, models
from odoo.exceptions import UserError


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    @api.constrains("name", "company_id")
    def _check_unique_pricelist_name(self):
        for pricelist in self:
            name = (pricelist.name or "").strip()
            if not name:
                continue

            company = pricelist.company_id
            domain = [
                ("id", "!=", pricelist.id),
                ("company_id", "=", company.id if company else False),
            ]
            candidates = self.with_context(active_test=False).search(domain)

            name_key = name.casefold()
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_key:
                    if company:
                        raise UserError(
                            _(
                                "A pricelist named \"%(name)s\" already exists for company "
                                "\"%(company)s\". Please choose a unique name.",
                                name=candidate_name,
                                company=company.display_name,
                            )
                        )
                    raise UserError(
                        _(
                            "A pricelist named \"%(name)s\" already exists among pricelists "
                            "shared across companies. Please choose a unique name.",
                            name=candidate_name,
                        )
                    )
