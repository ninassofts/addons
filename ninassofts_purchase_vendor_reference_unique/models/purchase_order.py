from odoo import _, api, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    @api.constrains("partner_ref", "partner_id")
    def _check_unique_vendor_reference(self):
        """Block duplicate vendor references for the same commercial vendor.

        The check is Python-only (no SQL constraint) so installation is safe on
        databases that already contain historical duplicates. Empty references are
        ignored. Comparison is trimmed exact match on partner_ref, scoped to the
        same commercial partner. Cancelled purchase orders are excluded so a
        cancelled/obsolete reference does not block a new legitimate order.
        """
        for order in self:
            ref = (order.partner_ref or "").strip()
            if not ref or not order.partner_id:
                continue
            commercial_partner = order.partner_id.commercial_partner_id

            # Detect duplicates within the same write/create batch.
            batch_duplicates = self.filtered(
                lambda po, order=order, ref=ref, commercial_partner=commercial_partner: (
                    po.id != order.id
                    and po.partner_id
                    and po.partner_id.commercial_partner_id == commercial_partner
                    and (po.partner_ref or "").strip() == ref
                    and po.state != "cancel"
                )
            )

            domain = [
                ("id", "not in", self.ids),
                ("partner_id.commercial_partner_id", "=", commercial_partner.id),
                ("state", "!=", "cancel"),
                ("partner_ref", "!=", False),
            ]
            # Search visible candidates then compare trimmed values in Python to
            # catch duplicates that differ only by surrounding whitespace.
            candidates = self.search(domain)
            db_duplicates = candidates.filtered(
                lambda po, ref=ref: (po.partner_ref or "").strip() == ref
            )

            duplicates = batch_duplicates | db_duplicates
            if duplicates:
                raise UserError(
                    _(
                        "The vendor reference '%(ref)s' is already used on another "
                        "purchase order (%(orders)s) for vendor '%(vendor)s'. "
                        "Please use a unique vendor reference.",
                        ref=ref,
                        orders=", ".join(duplicates.mapped("display_name")),
                        vendor=commercial_partner.display_name,
                    )
                )
