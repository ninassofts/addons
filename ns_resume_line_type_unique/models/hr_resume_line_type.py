from odoo import _, api, models
from odoo.exceptions import UserError


class HrResumeLineType(models.Model):
    _inherit = "hr.resume.line.type"

    @api.constrains("name")
    def _check_name_unique(self):
        """Prevent duplicate resume line type names.

        Comparison is trimmed and case-insensitive. Empty names are ignored.
        Search is performed with active_test=False defensively.
        """
        all_types = self.with_context(active_test=False).search([])
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            name_key = name.casefold()
            for other in all_types:
                if other.id == rec.id:
                    continue
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name_key:
                    raise UserError(
                        _(
                            "The resume line type name '%(name)s' already exists. "
                            "Please use a unique name.",
                            name=other_name,
                        )
                    )
