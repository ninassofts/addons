from odoo import api, models, _
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.constrains("ref", "partner_id", "move_type", "state")
    def _check_unique_vendor_bill_reference(self):
        """Block duplicate vendor bill references for the same commercial partner.

        The check is intentionally implemented in Python (no SQL unique constraint)
        so existing historical duplicates do not block module installation.
        """
        vendor_types = ("in_invoice", "in_refund")
        for move in self:
            ref = (move.ref or "").strip()
            if not ref:
                continue
            if move.move_type not in vendor_types:
                continue
            # Defensively ignore cancelled moves.
            if move.state == "cancel":
                continue

            commercial_partner = move.commercial_partner_id or move.partner_id.commercial_partner_id
            if not commercial_partner:
                continue

            domain = [
                ("id", "!=", move.id),
                ("move_type", "in", list(vendor_types)),
                ("state", "!=", "cancel"),
                ("ref", "!=", False),
                ("commercial_partner_id", "=", commercial_partner.id),
            ]
            candidates = self.search(domain)
            duplicate = next(
                (c for c in candidates if (c.ref or "").strip() == ref),
                None,
            )
            if duplicate:
                raise UserError(
                    _(
                        "A vendor bill/refund with the reference '%(ref)s' already exists "
                        "for vendor '%(vendor)s' (%(duplicate)s). "
                        "Please use a unique vendor reference.",
                        ref=ref,
                        vendor=commercial_partner.display_name,
                        duplicate=duplicate.display_name,
                    )
                )
