from odoo import _, api, models
from odoo.exceptions import ValidationError


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    @api.constrains("name")
    def _check_unique_resource_calendar_name(self):
        checked = self.filtered(lambda cal: (cal.name or "").strip())
        if not checked:
            return
        # sudo() is used only to read all calendars (including archived/inaccessible)
        # so duplicate detection is exhaustive; no data is written with sudo().
        all_calendars = self.sudo().with_context(active_test=False).search([])
        for calendar in checked:
            name = (calendar.name or "").strip().lower()
            duplicates = all_calendars.filtered(
                lambda other, current=calendar, normalized=name: (
                    other.id != current.id
                    and (other.name or "").strip().lower() == normalized
                )
            )
            if duplicates:
                names = ", ".join(duplicates[:3].mapped("display_name"))
                more = (
                    ""
                    if len(duplicates) <= 3
                    else _(" (+%s more)") % (len(duplicates) - 3)
                )
                raise ValidationError(
                    _(
                        "The working schedule name '%(name)s' is already used by: "
                        "%(names)s%(more)s.\nPlease use a unique name.",
                        name=(calendar.name or "").strip(),
                        names=names,
                        more=more,
                    )
                )
