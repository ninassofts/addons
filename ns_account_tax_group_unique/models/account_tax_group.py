from odoo import _, api, models
from odoo.exceptions import UserError


class AccountTaxGroup(models.Model):
    _inherit = "account.tax.group"

    @api.constrains("name", "company_id")
    def _check_unique_tax_group_name(self):
        """Prevent duplicate tax group names per company.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        Search is performed with active_test=False defensively (even though
        account.tax.group has no active field in standard Odoo).
        """
        for group in self:
            name = (group.name or "").strip()
            if not name or not group.company_id:
                continue
            domain = [
                ("id", "!=", group.id),
                ("company_id", "=", group.company_id.id),
            ]
            # No SQL unique constraint at install: existing duplicates must not
            # block module installation. We enforce uniqueness in Python only.
            # sudo() is used only to ensure the duplicate check is not bypassed by
            # record rules; no inaccessible data is returned to the user.
            candidates = self.sudo().with_context(active_test=False).search(domain)
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name.casefold():
                    raise UserError(
                        _(
                            "A tax group named '%(name)s' already exists for company '%(company)s'. "
                            "Please use a unique name.",
                            name=name,
                            company=group.company_id.display_name,
                        )
                    )
