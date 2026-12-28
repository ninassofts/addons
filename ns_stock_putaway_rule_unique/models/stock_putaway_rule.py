from odoo import _, api, models
from odoo.exceptions import UserError


class StockPutawayRule(models.Model):
    _inherit = "stock.putaway.rule"

    @api.constrains("name", "location_in_id")
    def _check_unique_putaway_rule_name(self):
        for rec in self:
            name = (rec.name or "").strip()
            if not name or not rec.location_in_id:
                continue
            normalized = name.casefold()
            others = self.with_context(active_test=False).sudo().search(
                [("id", "!=", rec.id), ("location_in_id", "=", rec.location_in_id.id)]
            )
            for other in others:
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "A putaway rule named '%(name)s' already exists for location "
                            "'%(location)s'. Please use a unique name (case and surrounding spaces are ignored).",
                            name=other.name,
                            location=rec.location_in_id.display_name,
                        )
                    )
