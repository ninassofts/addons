from odoo import _, api, models
from odoo.exceptions import UserError


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    @api.constrains("name", "company_id")
    def _check_unique_leave_type_name(self):
        """Block duplicate time off type names (trimmed, case-insensitive).

        Scope (per product spec):
        - same company: blocked
        - both records without company: blocked
        - different companies: allowed
        - one with company and one without company: allowed

        Archived records are included defensively (active_test=False).
        No SQL unique constraint is used on purpose to avoid upgrade/install
        failures on databases that already contain duplicates.
        """
        has_company = "company_id" in self._fields
        for rec in self:
            name = (rec.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()

            domain = [("id", "!=", rec.id)]
            if has_company:
                if rec.company_id:
                    domain.append(("company_id", "=", rec.company_id.id))
                else:
                    domain.append(("company_id", "=", False))

            # sudo() is used only to make the uniqueness check reliable regardless
            # of record rules; no record data is exposed to the caller.
            candidates = self.sudo().with_context(active_test=False).search(domain)

            conflict = False
            # Guard against duplicates inside the same create/write batch.
            for other in (self - rec):
                other_name = (other.name or "").strip()
                if not other_name or other_name.casefold() != normalized:
                    continue
                if has_company:
                    same_scope = (
                        rec.company_id.id == other.company_id.id
                        if rec.company_id
                        else not other.company_id
                    )
                    if not same_scope:
                        continue
                conflict = True
                break

            if not conflict:
                for other in candidates:
                    other_name = (other.name or "").strip()
                    if other_name and other_name.casefold() == normalized:
                        conflict = True
                        break

            if conflict:
                if has_company and rec.company_id:
                    raise UserError(
                        _(
                            "A time off type named \"%(name)s\" already exists for company "
                            "\"%(company)s\". Please choose a unique name.",
                            name=name,
                            company=rec.company_id.display_name,
                        )
                    )
                raise UserError(
                    _(
                        "A time off type named \"%(name)s\" already exists. "
                        "Please choose a unique name.",
                        name=name,
                    )
                )
