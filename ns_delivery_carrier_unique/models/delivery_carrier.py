from odoo import _, api, models
from odoo.exceptions import UserError


class DeliveryCarrier(models.Model):
    _inherit = "delivery.carrier"

    @api.constrains("name", "company_id")
    def _check_unique_delivery_carrier_name(self):
        """Block duplicate carrier names (trimmed, case-insensitive) per company.

        Scope key is company_id (False when unset). This means:
        - same company: blocked
        - both without company: blocked
        - different companies: allowed
        Archived carriers are included defensively (active_test=False).
        No SQL unique constraint is used to avoid install failures on existing
        duplicate data; the check is enforced on create/write via Python.
        """
        for carrier in self:
            name = (carrier.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            domain = [("id", "!=", carrier.id)]
            if carrier.company_id:
                domain.append(("company_id", "=", carrier.company_id.id))
            else:
                domain.append(("company_id", "=", False))

            # active_test=False to catch archived duplicates as well.
            candidates = self.with_context(active_test=False).search(domain)
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "A delivery method named '%(name)s' already exists "
                            "for the same company. Please choose a unique name.",
                            name=name,
                        )
                    )
