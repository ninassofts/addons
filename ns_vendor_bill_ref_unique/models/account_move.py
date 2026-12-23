from odoo import _, api, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.constrains("ref", "partner_id", "company_id", "move_type", "state")
    def _check_unique_vendor_bill_ref(self):
        """Block duplicate vendor bill references per vendor and company.

        The check is intentionally implemented in Python (no SQL unique constraint)
        to ignore empty references and apply trim + case-insensitive comparison.
        """
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            if move.state == "cancel":
                continue
            if not move.ref or not move.ref.strip():
                continue
            if not move.partner_id or not move.company_id:
                continue

            ref_normalized = move.ref.strip().lower()
            domain = [
                ("id", "not in", self.ids),
                ("move_type", "in", ("in_invoice", "in_refund")),
                ("state", "!=", "cancel"),
                ("partner_id", "=", move.partner_id.id),
                ("company_id", "=", move.company_id.id),
                ("ref", "!=", False),
            ]
            # sudo() is used only for this integrity lookup so duplicates are
            # detected even when the current user cannot read all accounting moves.
            # No data is returned or exposed; only the current move's data is shown.
            candidates = self.sudo().search(domain)
            duplicate = None
            for candidate in candidates:
                if candidate.ref and candidate.ref.strip().lower() == ref_normalized:
                    duplicate = candidate
                    break
            if duplicate:
                raise UserError(
                    _(
                        "Duplicate vendor bill reference detected: partner '%(partner)s' "
                        "already has a vendor bill with reference '%(reference)s' in company "
                        "'%(company)s'.",
                        partner=move.partner_id.display_name,
                        reference=move.ref.strip(),
                        company=move.company_id.display_name,
                    )
                )

        # Also guard against duplicates inside the same write/create batch.
        seen = {}
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            if move.state == "cancel":
                continue
            if not move.ref or not move.ref.strip():
                continue
            if not move.partner_id or not move.company_id:
                continue
            key = (move.company_id.id, move.partner_id.id, move.ref.strip().lower())
            if key in seen:
                raise UserError(
                    _(
                        "Duplicate vendor bill reference detected: partner '%(partner)s' "
                        "already has a vendor bill with reference '%(reference)s' in company "
                        "'%(company)s'.",
                        partner=move.partner_id.display_name,
                        reference=move.ref.strip(),
                        company=move.company_id.display_name,
                    )
                )
            seen[key] = move.id
