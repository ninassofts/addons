from odoo import _, api, models
from odoo.exceptions import UserError


class StockStorageCategory(models.Model):
    _inherit = "stock.storage.category"

    @api.constrains("name", "company_id")
    def _check_unique_storage_category_name_company(self):
        """Prevent duplicate storage category names within the same company.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        The search is performed with active_test=False to be defensive.
        """
        for company_id, recs in self._group_by_company().items():
            seen = {}
            for rec in recs:
                normalized = self._normalize_storage_category_name(rec.name)
                if not normalized:
                    continue
                duplicate = seen.get(normalized)
                if duplicate:
                    raise UserError(
                        _(
                            "The storage category name '%(name)s' is already used "
                            "for company '%(company)s'. Please choose a unique name.",
                            name=rec.name.strip(),
                            company=rec.company_id.display_name or _("No company"),
                        )
                    )
                seen[normalized] = rec

            candidates = self.with_context(active_test=False).search([
                ("id", "not in", recs.ids),
                ("company_id", "=", company_id),
            ])
            existing = {}
            for candidate in candidates:
                normalized = self._normalize_storage_category_name(candidate.name)
                if normalized and normalized not in existing:
                    existing[normalized] = candidate

            for rec in recs:
                normalized = self._normalize_storage_category_name(rec.name)
                if not normalized:
                    continue
                duplicate = existing.get(normalized)
                if duplicate:
                    raise UserError(
                        _(
                            "The storage category name '%(name)s' is already used "
                            "for company '%(company)s'. Please choose a unique name.",
                            name=rec.name.strip(),
                            company=rec.company_id.display_name or _("No company"),
                        )
                    )

    def _group_by_company(self):
        grouped = {}
        for rec in self:
            company_key = rec.company_id.id or False
            grouped.setdefault(company_key, self.browse())
            grouped[company_key] |= rec
        return grouped

    @staticmethod
    def _normalize_storage_category_name(name):
        return (name or "").strip().casefold()
