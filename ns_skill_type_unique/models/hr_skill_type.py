from odoo import _, api, models
from odoo.exceptions import UserError


class HrSkillType(models.Model):
    _inherit = "hr.skill.type"

    @api.constrains("name")
    def _check_unique_skill_type_name(self):
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            others = self.with_context(active_test=False).sudo().search(
                [("id", "!=", rec.id)]
            )
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "A skill type named '%(name)s' already exists. "
                            "Please use a unique name (case and surrounding spaces are ignored).",
                            name=other.name,
                        )
                    )
