import base64
import csv
import io

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class StaleResourceCalendarCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.resource.calendar.cleanup.wizard"
    _description = "Stale Resource Calendar Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.resource.calendar.cleanup.wizard.line",
        "wizard_id",
        string="Candidate Calendars",
    )
    scan_summary = fields.Text(string="Scan Summary", readonly=True)
    scanned = fields.Boolean(string="Scanned", default=False)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    def _get_ignore_models(self):
        self.ensure_one()
        return {
            self._name,
            "ninassofts.stale.resource.calendar.cleanup.wizard.line",
            "ninassofts.stale.resource.calendar.cleanup.log",
            "resource.calendar.attendance",
            "resource.calendar.leaves",
        }

    def _iter_calendar_reference_fields(self):
        """Return (model_name, field_name, field) for stored calendar refs.

        Defensive registry scan: includes any stored Many2one/M2many field
        whose comodel is resource.calendar, except internal/technical models.
        """
        self.ensure_one()
        ignore_models = self._get_ignore_models()
        registry_models = getattr(self.env.registry, "models", self.env.registry)
        for model_name in registry_models:
            if model_name in ignore_models:
                continue
            if model_name.startswith("ninassofts.stale.resource.calendar.cleanup."):
                continue
            if not model_name or model_name not in self.env:
                continue
            try:
                model = self.env[model_name]
            except Exception:
                continue
            if getattr(model, "_transient", False):
                continue
            if getattr(model, "_abstract", False):
                continue
            for field_name, field in model._fields.items():
                if field_name == "id":
                    continue
                if not getattr(field, "store", False):
                    continue
                if field.type not in ("many2one", "many2many"):
                    continue
                if getattr(field, "comodel_name", None) != "resource.calendar":
                    continue
                # Internal one2many-style child links owned by the calendar.
                if model_name.startswith("resource.calendar.") and field_name == "calendar_id":
                    continue
                yield model_name, field_name, field

    def _get_calendar_external_references(self, calendars):
        """Map calendar id to a list of external reference descriptors."""
        self.ensure_one()
        refs = {calendar.id: [] for calendar in calendars}
        if not calendars:
            return refs
        for model_name, field_name, field in self._iter_calendar_reference_fields():
            model = self.env[model_name]
            try:
                domain_operator = "=" if field.type == "many2one" else "in"
                for calendar in calendars:
                    count = model.search_count([(field_name, domain_operator, calendar.id)])
                    if count:
                        refs[calendar.id].append(
                            {
                                "model": model_name,
                                "field": field_name,
                                "count": int(count),
                            }
                        )
            except Exception:
                # Defensive: skip inaccessible/unsupported fields or models.
                continue
        return refs

    def _format_reference_details(self, reference_items):
        self.ensure_one()
        if not reference_items:
            return _("No external references found.")
        parts = []
        for item in reference_items:
            parts.append(
                _("%(model)s.%(field)s (%(count)s)", model=item["model"], field=item["field"], count=item["count"])
            )
        return ", ".join(parts)

    def _is_calendar_still_used(self, calendar):
        """Server-side recheck before cleanup."""
        self.ensure_one()
        refs = self._get_calendar_external_references(calendar)
        return bool(refs.get(calendar.id))

    def _get_calendar_values(self, calendar):
        vals = {
            "name": calendar.display_name or calendar.name if "name" in calendar._fields else str(calendar.id),
            "company_id": False,
            "active": True,
        }
        if "company_id" in calendar._fields and calendar.company_id:
            vals["company_id"] = calendar.company_id.id
        if "active" in calendar._fields:
            vals["active"] = bool(calendar.active)
        if "name" in calendar._fields:
            vals["name"] = calendar.name or vals["name"]
        return vals

    def action_scan(self):
        self.ensure_one()
        calendar_model = self.env["resource.calendar"]
        # Scan active calendars by default; stale candidates are expected to be active.
        calendars = calendar_model.search([])
        references = self._get_calendar_external_references(calendars)

        lines = []
        stale_count = 0
        used_count = 0
        for calendar in calendars:
            ref_items = references.get(calendar.id, [])
            if ref_items:
                used_count += 1
                continue
            stale_count += 1
            cal_vals = self._get_calendar_values(calendar)
            lines.append(
                Command.create(
                    {
                        "calendar_id": calendar.id,
                        "calendar_name": cal_vals["name"],
                        "company_id": cal_vals["company_id"],
                        "active_value": cal_vals["active"],
                        "reference_count": 0,
                        "reference_details": self._format_reference_details(ref_items),
                        "selected": True,
                    }
                )
            )

        self.line_ids = [Command.clear()] + lines
        self.scanned = True
        self.export_file = False
        self.export_filename = False
        self.scan_summary = _(
            "Scanned %(total)s calendar(s): %(stale)s stale candidate(s), %(used)s with external references.",
            total=len(calendars),
            stale=stale_count,
            used=used_count,
        )
        return self._action_reload()

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before exporting."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            ["calendar_id", "calendar_name", "company", "active", "reference_count", "reference_details", "selected"]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.calendar_id.id or "",
                    line.calendar_name or "",
                    line.company_id.display_name if line.company_id else "",
                    "yes" if line.active_value else "no",
                    line.reference_count,
                    line.reference_details or "",
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_resource_calendars_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"export_file": content, "export_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=export_file&filename_field=export_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def _log_action(self, calendar, action_taken, details):
        self.ensure_one()
        calendar_vals = self._get_calendar_values(calendar)
        self.env["ninassofts.stale.resource.calendar.cleanup.log"].create(
            {
                "name": _("Calendar cleanup: %s") % (calendar_vals["name"] or calendar.id),
                "user_id": self.env.user.id,
                "calendar_id": calendar.id if action_taken != "unlink" else False,
                "calendar_name": calendar_vals["name"],
                "company_id": calendar_vals["company_id"],
                "action_taken": action_taken,
                "details": details,
            }
        )

    def action_cleanup(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before cleaning up."))

        selected_lines = self.line_ids.filtered(lambda line: line.selected and line.calendar_id)
        if not selected_lines:
            raise UserError(_("Please select at least one stale calendar to clean up."))

        cleaned = 0
        skipped = 0
        errors = 0
        for line in selected_lines:
            calendar = line.calendar_id.exists()
            if not calendar:
                skipped += 1
                continue

            # Server-side recheck to avoid removing a calendar that became used.
            refs = self._get_calendar_external_references(calendar)
            ref_items = refs.get(calendar.id, [])
            if ref_items:
                skipped += 1
                details = self._format_reference_details(ref_items)
                line.write(
                    {
                        "reference_count": sum(item["count"] for item in ref_items),
                        "reference_details": details,
                        "selected": False,
                    }
                )
                self._log_action(calendar, "skip", _("Skipped during cleanup: %s") % details)
                continue

            try:
                cal_name = self._get_calendar_values(calendar)["name"]
                if "active" in calendar._fields:
                    calendar.write({"active": False})
                    action_taken = "archive"
                    details = _("Archived unused calendar '%s'.") % cal_name
                else:
                    # No active field: unlink only when still unused (rechecked above).
                    calendar.unlink()
                    action_taken = "unlink"
                    details = _("Deleted unused calendar '%s' (no active field available).") % cal_name
                cleaned += 1
                self.env["ninassofts.stale.resource.calendar.cleanup.log"].create(
                    {
                        "name": _("Calendar cleanup: %s") % cal_name,
                        "user_id": self.env.user.id,
                        "calendar_id": False if action_taken == "unlink" else calendar.id,
                        "calendar_name": cal_name,
                        "company_id": line.company_id.id or False,
                        "action_taken": action_taken,
                        "details": details,
                    }
                )
                line.unlink()
            except Exception as exc:
                errors += 1
                self._log_action(calendar.exists() or calendar, "error", _("Cleanup failed: %s") % str(exc))

        self.scan_summary = _(
            "Cleanup finished: %(cleaned)s cleaned, %(skipped)s skipped, %(errors)s error(s).",
            cleaned=cleaned,
            skipped=skipped,
            errors=errors,
        )
        self.export_file = False
        self.export_filename = False
        # Refresh remaining lines to reflect current state.
        remaining = self.line_ids.exists()
        if remaining:
            remaining_calendars = remaining.mapped("calendar_id").exists()
            refs = self._get_calendar_external_references(remaining_calendars)
            for line in remaining:
                cal = line.calendar_id.exists()
                if not cal:
                    continue
                ref_items = refs.get(cal.id, [])
                line.write(
                    {
                        "reference_count": sum(item["count"] for item in ref_items),
                        "reference_details": self._format_reference_details(ref_items),
                        "selected": False if ref_items else line.selected,
                    }
                )
        return self._action_reload()

    @api.model
    def cron_cleanup_stale_resource_calendars(self):
        """Optional cron (OFF by default): archive/delete clearly stale calendars.

        The cron is conservative: it only cleans calendars with no external
        references at the time of execution and rechecks each calendar before
        applying the action.
        """
        wizard = self.create({})
        calendar_model = self.env["resource.calendar"]
        calendars = calendar_model.search([])
        references = wizard._get_calendar_external_references(calendars)
        for calendar in calendars:
            if references.get(calendar.id):
                continue
            # Server-side recheck.
            refs = wizard._get_calendar_external_references(calendar)
            if refs.get(calendar.id):
                continue
            cal_name = wizard._get_calendar_values(calendar)["name"]
            company_id = wizard._get_calendar_values(calendar)["company_id"]
            try:
                if "active" in calendar._fields:
                    calendar.write({"active": False})
                    action_taken = "archive"
                    details = _("Cron archived unused calendar '%s'.") % cal_name
                    calendar_id = calendar.id
                else:
                    calendar.unlink()
                    action_taken = "unlink"
                    details = _("Cron deleted unused calendar '%s' (no active field available).") % cal_name
                    calendar_id = False
                self.env["ninassofts.stale.resource.calendar.cleanup.log"].create(
                    {
                        "name": _("Cron calendar cleanup: %s") % cal_name,
                        "user_id": self.env.user.id,
                        "calendar_id": calendar_id,
                        "calendar_name": cal_name,
                        "company_id": company_id,
                        "action_taken": action_taken,
                        "details": details,
                    }
                )
            except Exception as exc:
                self.env["ninassofts.stale.resource.calendar.cleanup.log"].create(
                    {
                        "name": _("Cron calendar cleanup: %s") % cal_name,
                        "user_id": self.env.user.id,
                        "calendar_id": calendar.id if calendar.exists() else False,
                        "calendar_name": cal_name,
                        "company_id": company_id,
                        "action_taken": "error",
                        "details": _("Cron cleanup failed: %s") % str(exc),
                    }
                )
        return True


class StaleResourceCalendarCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.resource.calendar.cleanup.wizard.line"
    _description = "Stale Resource Calendar Cleanup Wizard Line"
    _order = "calendar_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.resource.calendar.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    calendar_id = fields.Many2one(
        "resource.calendar",
        string="Calendar",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    calendar_name = fields.Char(string="Calendar Name", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True, ondelete="set null")
    active_value = fields.Boolean(string="Active", readonly=True)
    reference_count = fields.Integer(string="References", readonly=True, default=0)
    reference_details = fields.Char(string="Reference Details", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
