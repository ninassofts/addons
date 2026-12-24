from odoo import _, api, models
from odoo.exceptions import ValidationError


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    @api.constrains("name", "company_id")
    def _check_unique_calendar_name(self):
        for calendar in self:
            name = (calendar.name or "").strip()
            if not name:
                continue

            domain = [("id", "!=", calendar.id)]
            if "company_id" in self._fields:
                company = calendar.company_id
                domain.append(("company_id", "=", company.id if company else False))

            # sudo() is used only to ensure the uniqueness check sees all calendars
            # across record rules; no data is returned, only existence is checked.
            candidates = self.sudo().with_context(active_test=False).search(domain)
            name_norm = name.casefold()
            for candidate in candidates:
                candidate_name = (candidate.name or "").strip()
                if candidate_name and candidate_name.casefold() == name_norm:
                    if calendar.company_id:
                        raise ValidationError(
                            _(
                                "A working schedule named '%(name)s' already exists for company '%(company)s'. "
                                "Please use a unique name.",
                                name=name,
                                company=calendar.company_id.display_name,
                            )
                        )
                    raise ValidationError(
                        _(
                            "A working schedule named '%(name)s' already exists without a company. "
                            "Please use a unique name.",
                            name=name,
                        )
                    )
