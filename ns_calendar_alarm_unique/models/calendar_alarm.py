from odoo import _, api, models
from odoo.exceptions import UserError


class CalendarAlarm(models.Model):
    _inherit = "calendar.alarm"

    @api.constrains("name")
    def _check_unique_alarm_name(self):
        """Block duplicate alarm names (trimmed, case-insensitive).

        Empty names are ignored. Search is performed with active_test=False so
        archived alarms are also considered defensively.
        """
        all_alarms = self.with_context(active_test=False).search([])
        for alarm in self:
            name = (alarm.name or "").strip()
            if not name:
                continue
            normalized = name.casefold()
            for other in all_alarms:
                if other.id == alarm.id:
                    continue
                other_name = (other.name or "").strip()
                if other_name and other_name.casefold() == normalized:
                    raise UserError(
                        _(
                            "An alarm with the name '%(name)s' already exists. "
                            "Please choose a unique alarm name.",
                            name=name,
                        )
                    )
