from odoo import api, models, _
from odoo.exceptions import UserError


class HrDepartureReason(models.Model):
    _inherit = "hr.departure.reason"

    @api.constrains("name")
    def _check_unique_departure_reason_name(self):
        """Block duplicate departure reason names (trimmed, case-insensitive).

        No SQL unique constraint is added on purpose to avoid install failures
        on databases that already contain duplicates. Archived records are
        included defensively via active_test=False.
        """
        for reason in self:
            name = (reason.name or "").strip()
            if not name:
                continue
            others = self.with_context(active_test=False).search([("id", "!=", reason.id)])
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name.casefold():
                    raise UserError(
                        _(
                            "A departure reason named '%(name)s' already exists. "
                            "Please choose a unique name.",
                            name=other_name,
                        )
                    )
