from odoo import api, models
from odoo.exceptions import UserError


class AccountJournal(models.Model):
    _inherit = "account.journal"

    @api.constrains("name")
    def _check_name_unique(self):
        """Block duplicate account journal names.

        Defensive constraint: names are compared trimmed and case-insensitively.
        Empty names are ignored. The search includes archived journals
        (active_test=False) so a reactivated journal cannot collide with an
        archived one. Implemented as a Python constraint (not SQL) so existing
        databases that already contain duplicates can still install the module.
        """
        Journal = self.with_context(active_test=False)
        for journal in self:
            name = (journal.name or "").strip()
            if not name:
                continue
            # Coarse filter for performance; ilike catches space-padded stored values.
            candidates = Journal.search(
                [
                    ("id", "!=", journal.id),
                    ("name", "ilike", "%" + name + "%"),
                ]
            )
            duplicates = candidates.filtered(
                lambda j, name=name: (j.name or "").strip().lower() == name.lower()
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                if len(duplicates) > 3:
                    names = "%s, ..." % names
                raise UserError(
                    self.env._(
                        "The journal name '%(name)s' is already used by another "
                        "journal: %(names)s. Journal names must be unique.",
                        name=name,
                        names=names,
                    )
                )
