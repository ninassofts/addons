from odoo import _, api, models
from odoo.exceptions import UserError


class AccountGroup(models.Model):
    _inherit = "account.group"

    @api.constrains("name", "company_id")
    def _check_unique_account_group_name(self):
        for company, records in self.grouped("company_id").items():
            self._check_unique_account_group_name_for_company(company, records)

    def _check_unique_account_group_name_for_company(self, company, records):
        normalized = {}
        for rec in records:
            key = self._normalize_account_group_name(rec.name)
            if not key:
                continue
            if key in normalized:
                raise UserError(
                    _(
                        "The account group name '%(name)s' is already used in company '%(company)s'. "
                        "Please choose a unique name.",
                        name=rec.name.strip(),
                        company=company.display_name if company else self.env.company.display_name,
                    )
                )
            normalized[key] = rec

        if not normalized:
            return

        domain = [("id", "not in", records.ids)]
        if company:
            domain.append(("company_id", "=", company.id))
        else:
            domain.append(("company_id", "=", False))

        others = self.with_context(active_test=False).search(domain)
        for other in others:
            other_key = self._normalize_account_group_name(other.name)
            if not other_key:
                continue
            duplicate = normalized.get(other_key)
            if duplicate:
                raise UserError(
                    _(
                        "The account group name '%(name)s' is already used in company '%(company)s'. "
                        "Please choose a unique name.",
                        name=duplicate.name.strip(),
                        company=company.display_name if company else self.env.company.display_name,
                    )
                )

    @staticmethod
    def _normalize_account_group_name(name):
        if not name:
            return ""
        return " ".join(name.strip().lower().split())
