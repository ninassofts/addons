from odoo import _, api, models
from odoo.exceptions import UserError


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.constrains("ref")
    def _check_unique_partner_ref(self):
        """Ensure partner internal reference is unique (trimmed, exact match).

        Empty references are ignored. The check includes archived partners
        (active_test=False) to prevent duplicates across active and archived
        records. No SQL unique constraint is used to avoid installation
        failures on databases that already contain duplicate legacy data.
        """
        for partner in self:
            ref_clean = (partner.ref or "").strip()
            if not ref_clean:
                continue

            # Narrow candidates in DB, then confirm trimmed exact match in Python.
            # This stays defensive for values stored with surrounding spaces.
            candidates = self.with_context(active_test=False).search(
                [
                    ("id", "!=", partner.id),
                    ("ref", "!=", False),
                    ("ref", "ilike", ref_clean),
                ]
            )
            duplicates = candidates.filtered(
                lambda p, ref_clean=ref_clean: (p.ref or "").strip() == ref_clean
            )
            if duplicates:
                duplicate = duplicates[:1]
                raise UserError(
                    _(
                        "The internal reference '%(ref)s' is already used by another "
                        "contact (%(name)s, ID %(id)s). Please use a unique reference.",
                        ref=ref_clean,
                        name=duplicate.display_name,
                        id=duplicate.id,
                    )
                )
