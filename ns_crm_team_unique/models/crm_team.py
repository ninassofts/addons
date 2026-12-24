from odoo import _, api, models
from odoo.exceptions import UserError


class CrmTeam(models.Model):
    _inherit = "crm.team"

    @api.constrains("name", "company_id")
    def _check_unique_sales_team_name(self):
        """Prevent duplicate sales team names.

        Rules (V1):
        - ignore empty names
        - trimmed, case-insensitive comparison
        - search across archived records (active_test=False)
        - company scope:
          * same company -> blocked
          * both without company -> blocked
          * one with company and one without company -> blocked (global conflict)
          * different companies -> allowed
        """
        for team in self:
            name = (team.name or "").strip()
            if not name:
                continue
            name_norm = name.casefold()
            company = team.company_id

            domain = [("id", "!=", team.id)]
            if company:
                # A company-specific team conflicts with same-company or global teams.
                domain.append(("company_id", "in", [company.id, False]))
            # If no company (global), search all teams: a global name conflicts
            # with any company-specific or global team of the same name.

            candidates = self.with_context(active_test=False).search(domain)
            for other in candidates:
                other_name = (other.name or "").strip()
                if not other_name or other_name.casefold() != name_norm:
                    continue
                if self._names_conflict_in_company_scope(company, other.company_id):
                    raise UserError(self._build_duplicate_name_error(name, company, other))

    @api.model
    def _names_conflict_in_company_scope(self, company, other_company):
        """Return True when two same-name teams conflict under company scoping."""
        # Different companies are allowed.
        if company and other_company and company.id != other_company.id:
            return False
        # Same company, both without company, or mixed global/company -> conflict.
        return True

    @api.model
    def _build_duplicate_name_error(self, name, company, other):
        other_company = other.company_id
        if company:
            company_label = company.display_name
        elif other_company:
            company_label = other_company.display_name
        else:
            company_label = False

        if company_label:
            return _(
                "The sales team name '%(name)s' is already used in company '%(company)s'. "
                "Please choose a unique name.",
                name=name,
                company=company_label,
            )
        return _(
            "The sales team name '%(name)s' is already used. Please choose a unique name.",
            name=name,
        )

