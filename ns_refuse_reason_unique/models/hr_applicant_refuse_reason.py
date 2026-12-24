from odoo import _, api, models
from odoo.exceptions import ValidationError


class HrApplicantRefuseReason(models.Model):
    _inherit = "hr.applicant.refuse.reason"

    @api.constrains("name", "active")
    def _check_unique_refuse_reason_name(self):
        """Block duplicate refuse reason names (trimmed, case-insensitive).

        The check is global (no company_id on this model) and scans archived
        records defensively (active_test=False) to avoid reactivation duplicates.
        No SQL unique constraint is added to keep installation safe on databases
        that may already contain duplicates.
        """
        for reason in self:
            name = (reason.name or "").strip()
            if not name:
                continue
            # Narrow with a case-insensitive lookup, then confirm with normalized
            # Python comparison to cover trimmed equality on both sides.
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", reason.id),
                ("name", "=ilike", name),
            ])
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name.casefold():
                    raise ValidationError(
                        _(
                            "A refuse reason named '%(name)s' already exists. "
                            "Please use a unique name.",
                            name=name,
                        )
                    )
