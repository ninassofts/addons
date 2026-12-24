from odoo import _, api, models
from odoo.exceptions import ValidationError


class SaleOrderTemplate(models.Model):
    _inherit = "sale.order.template"

    @api.constrains("name", "company_id")
    def _check_unique_name_company(self):
        """Prevent duplicate template names within the same company.

        Comparison is case-insensitive and trims surrounding whitespace.
        Empty names are ignored (the base field is required).
        Archived templates are included defensively to avoid reactivating duplicates.
        Scope: same company, or both without company. Different companies are allowed.
        """
        for template in self:
            name = (template.name or "").strip()
            if not name:
                continue
            normalized_name = name.casefold()
            company = template.company_id

            # Guard against duplicates inside the same write/create batch.
            for other in self:
                if other.id == template.id:
                    continue
                if other.company_id != company:
                    continue
                if (other.name or "").strip().casefold() == normalized_name:
                    self._raise_duplicate_template_name(other.name or name, company)

            domain = [("id", "not in", self.ids)]
            if company:
                domain.append(("company_id", "=", company.id))
            else:
                domain.append(("company_id", "=", False))

            candidates = self.with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name.casefold() == normalized_name:
                    self._raise_duplicate_template_name(candidate_name, company)

    def _raise_duplicate_template_name(self, name, company):
        if company:
            raise ValidationError(
                _(
                    "A quotation template named '%(name)s' already exists "
                    "for company '%(company)s'. Please use a unique name.",
                    name=name.strip(),
                    company=company.display_name,
                )
            )
        raise ValidationError(
            _(
                "A quotation template named '%(name)s' already exists. "
                "Please use a unique name.",
                name=name.strip(),
            )
        )
