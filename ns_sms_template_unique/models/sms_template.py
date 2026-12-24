from odoo import api, models, _
from odoo.exceptions import UserError


class SmsTemplate(models.Model):
    _inherit = "sms.template"

    @api.constrains("name")
    def _check_sms_template_name_unique(self):
        """Prevent duplicate SMS template names (trimmed, case-insensitive).

        - Ignores empty/whitespace-only names (name is not required in core).
        - Searches across archived records defensively (active_test=False).
        - No SQL unique constraint: safe for databases with existing duplicates.
        """
        for template in self:
            name = (template.name or "").strip()
            if not name:
                continue
            candidates = self.with_context(active_test=False).search([
                ("id", "!=", template.id),
                ("name", "!=", False),
            ])
            for other in candidates:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == name.casefold():
                    raise UserError(_(
                        "An SMS template named '%(name)s' already exists. "
                        "Please use a unique name (comparison ignores case and surrounding spaces).",
                        name=name,
                    ))
