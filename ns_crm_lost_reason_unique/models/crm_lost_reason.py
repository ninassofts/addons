from odoo import _, api, models
from odoo.exceptions import UserError


class CrmLostReason(models.Model):
    _inherit = "crm.lost.reason"

    @api.constrains("name")
    def _check_unique_lost_reason_name(self):
        for reason in self:
            name = (reason.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            # Search across archived records defensively (active_test=False).
            others = self.with_context(active_test=False).search([("id", "!=", reason.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _("The lost reason '%s' already exists. Please use a unique name.") % name
                    )
