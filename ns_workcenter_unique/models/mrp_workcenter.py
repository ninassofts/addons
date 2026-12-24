from odoo import _, api, models
from odoo.exceptions import UserError


class MrpWorkcenter(models.Model):
    _inherit = "mrp.workcenter"

    @api.constrains("name", "company_id")
    def _check_unique_workcenter_name(self):
        for workcenter in self:
            name = (workcenter.name or "").strip()
            if not name:
                continue
            name_key = name.casefold()
            domain = [("id", "!=", workcenter.id)]
            if "company_id" in workcenter._fields:
                if workcenter.company_id:
                    domain.append(("company_id", "=", workcenter.company_id.id))
                else:
                    domain.append(("company_id", "=", False))
            # Search across archived records defensively (active_test=False).
            candidates = self.with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if not candidate_name or candidate_name.casefold() != name_key:
                    continue
                # Scope rule: block same company or both without company.
                if "company_id" in workcenter._fields:
                    both_without_company = not workcenter.company_id and not candidate.company_id
                    same_company = (
                        bool(workcenter.company_id)
                        and candidate.company_id.id == workcenter.company_id.id
                    )
                    if not (both_without_company or same_company):
                        continue
                if workcenter.company_id:
                    raise UserError(
                        _(
                            "A work center with the name '%(name)s' already exists in company '%(company)s'. "
                            "Please choose a unique name.",
                            name=name,
                            company=workcenter.company_id.display_name,
                        )
                    )
                raise UserError(
                    _(
                        "A work center with the name '%(name)s' already exists. "
                        "Please choose a unique name.",
                        name=name,
                    )
                )
