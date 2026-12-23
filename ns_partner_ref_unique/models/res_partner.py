from odoo import api, models, _
from odoo.exceptions import UserError


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.constrains("ref", "company_id")
    def _check_unique_partner_ref(self):
        """Block duplicate internal references.

        Rules (V1):
        - Ignore empty references.
        - Compare trimmed values, case-insensitively.
        - Scope by company: duplicates are blocked within the same company and
          when both partners have no company. A shared partner (no company)
          also conflicts with a company-specific partner to avoid ambiguity.
        - Search across archived partners (active_test=False) defensively.
        - Python constraint only (no SQL unique) to avoid install failures on
          databases that already contain duplicates.
        """
        for partner in self:
            ref = (partner.ref or "").strip()
            if not ref:
                continue

            # Use sudo() only to ensure the uniqueness check is not bypassed by
            # record rules; no data is exposed beyond the duplicate's display name.
            Partner = self.with_context(active_test=False).sudo()
            domain = [
                ("id", "!=", partner.id),
                # Narrow by DB (case-insensitive); final check is done in Python
                # to enforce trim + casefold normalization.
                ("ref", "ilike", ref),
            ]
            if partner.company_id:
                # Conflict with same company or shared (no company) contacts.
                domain.append(("company_id", "in", [partner.company_id.id, False]))
            # If partner has no company, conflict with any contact (all companies
            # and shared) to prevent ambiguous duplicates.

            candidates = Partner.search(domain)
            ref_norm = ref.casefold()
            duplicates = candidates.filtered(
                lambda p, ref_norm=ref_norm: (p.ref or "").strip().casefold() == ref_norm
            )
            if not duplicates:
                continue

            duplicate = duplicates[:1]
            if partner.company_id and duplicate.company_id == partner.company_id:
                scope = _("company '%s'") % partner.company_id.display_name
            elif not partner.company_id and not duplicate.company_id:
                scope = _("contacts without a company")
            elif partner.company_id and not duplicate.company_id:
                scope = _("a shared contact (no company) and company '%s'") % partner.company_id.display_name
            else:
                scope = _("company '%s' and a shared contact") % duplicate.company_id.display_name

            raise UserError(
                _(
                    "The internal reference '%(ref)s' is already used by contact '%(duplicate)s' (%(scope)s). "
                    "Please enter a unique reference.",
                    ref=ref,
                    duplicate=duplicate.display_name,
                    scope=scope,
                )
            )
