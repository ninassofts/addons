from odoo import _, api, models
from odoo.exceptions import UserError


class AccountIncoterms(models.Model):
    _inherit = "account.incoterms"

    @api.constrains("name")
    def _check_unique_incoterms_name(self):
        checked = self.filtered(lambda rec: (rec.name or "").strip())
        if not checked:
            return
        # Search across archived records defensively (active_test=False).
        # No SQL unique constraint at install to avoid breaking existing databases.
        all_records = self.sudo().with_context(active_test=False).search([])
        for rec in checked:
            name = (rec.name or "").strip().lower()
            duplicates = all_records.filtered(
                lambda rr, rec_id=rec.id, normalized=name: rr.id != rec_id
                and (rr.name or "").strip().lower() == normalized
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = "" if len(duplicates) <= 3 else _(" (+%s more)") % (len(duplicates) - 3)
                raise UserError(_(
                    "The incoterm name '%(name)s' is already used by: %(names)s%(more)s.\n"
                    "Please use a unique name.",
                    name=(rec.name or "").strip(),
                    names=names,
                    more=more,
                ))
