from odoo import _, api, models
from odoo.exceptions import UserError


class HrWorkLocation(models.Model):
    _inherit = "hr.work.location"

    @api.constrains("name", "company_id")
    def _check_unique_work_location_name(self):
        """Block duplicate work location names per company.

        Rules (V1):
        - comparison is trimmed + case-insensitive
        - empty names are ignored
        - search includes archived records defensively (active_test=False)
        - scope is company_id (same company => blocked; different company => allowed)
        - both without company (defensive, company_id is required in 18.0) => blocked
        No SQL unique constraint is added (existing databases may contain duplicates).
        """
        by_company = {}
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            company = rec.company_id
            company_id = company.id or False
            key = name.casefold()
            company_bucket = by_company.setdefault(
                company_id, {"company": company, "names": {}}
            )
            if key in company_bucket["names"]:
                raise self._work_location_duplicate_error(name, company)
            company_bucket["names"][key] = name

        for company_id, data in by_company.items():
            domain = [("id", "not in", self.ids), ("company_id", "=", company_id)]
            candidates = self.with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_key = (candidate.name or "").strip().casefold()
                if candidate_key in data["names"]:
                    raise self._work_location_duplicate_error(
                        (candidate.name or "").strip() or data["names"][candidate_key],
                        data["company"],
                    )

    def _work_location_duplicate_error(self, name, company):
        return UserError(
            _(
                "A work location named '%(name)s' already exists for company '%(company)s'. "
                "Please use a unique name.",
                name=name,
                company=company.display_name if company else _("No company"),
            )
        )
