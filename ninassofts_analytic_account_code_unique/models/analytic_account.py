from odoo import _, api, models
from odoo.exceptions import ValidationError


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    @api.constrains("code")
    def _check_unique_analytic_code(self):
        if "code" not in self._fields:
            return
        checked = self.filtered(lambda a: (a.code or "").strip())
        if not checked:
            return
        # Search across archived records defensively. sudo() is only used to
        # detect duplicates outside the current user's visibility.
        all_accounts = self.sudo().with_context(active_test=False).search(
            [("code", "!=", False)]
        )
        for account in checked:
            code = (account.code or "").strip().lower()
            duplicates = all_accounts.filtered(
                lambda aa, aid=account.id, c=code: (
                    aa.id != aid and (aa.code or "").strip().lower() == c
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise ValidationError(_(
                    "The analytic account code '%(code)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique code.",
                    code=(account.code or "").strip(),
                    names=names,
                    more=more,
                ))
