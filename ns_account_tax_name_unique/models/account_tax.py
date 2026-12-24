from odoo import _, api, models
from odoo.exceptions import ValidationError


class AccountTax(models.Model):
    _inherit = "account.tax"

    @api.constrains("name", "company_id")
    def _check_unique_tax_name(self):
        """Prevent duplicate tax names within the same company.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        Archived taxes are checked defensively (active_test=False).
        No SQL unique constraint is added at install to avoid failures on
        databases that already contain duplicates.
        """
        seen = {}
        for tax in self:
            name = (tax.name or "").strip()
            if not name:
                continue
            company_id = tax.company_id.id if tax.company_id else False
            name_folded = name.casefold()
            key = (company_id, name_folded)
            if key in seen and seen[key] != tax.id:
                company_label = (
                    tax.company_id.display_name if tax.company_id else _("No company")
                )
                raise ValidationError(
                    _(
                        "A tax named '%(tax_name)s' already exists for company '%(company)s'. "
                        "Please use a unique tax name.",
                        tax_name=name,
                        company=company_label,
                    )
                )
            seen[key] = tax.id

            domain = [
                ("id", "!=", tax.id),
                ("company_id", "=", company_id),
            ]
            # Defensively include archived taxes in the duplicate search.
            candidates = self.with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_folded:
                    company_label = (
                        tax.company_id.display_name
                        if tax.company_id
                        else _("No company")
                    )
                    raise ValidationError(
                        _(
                            "A tax named '%(tax_name)s' already exists for company '%(company)s'. "
                            "Please use a unique tax name.",
                            tax_name=candidate.name.strip(),
                            company=company_label,
                        )
                    )
