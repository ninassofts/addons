import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleMailActivityTypeCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.mail.activity.type.cleanup.wizard"
    _description = "Stale Mail Activity Type Cleanup Wizard"

    @api.model
    def _cron_archive_stale_activity_types(self):
        """Cron entry point (disabled by default).

        Runs with safe defaults: 365 days, include never-used types.
        Archives only types that pass the server-side recheck.
        """
        wizard = self.create(
            {
                "threshold_days": 365,
                "include_never_used": True,
            }
        )
        wizard.action_preview()
        if wizard.line_ids:
            wizard.action_archive_selected()

    threshold_days = fields.Integer(
        string="Inactive Since (Days)",
        default=365,
        required=True,
        help="Activity types with no recent activity at or after the cutoff date are considered stale.",
    )
    include_never_used = fields.Boolean(
        string="Include Never Used",
        default=True,
        help="Include active activity types that have never been used on any activity.",
    )
    category = fields.Selection(
        selection="_selection_category",
        string="Category",
        help="Optional filter. Applied only when mail.activity.type has a category field.",
    )
    res_model = fields.Char(
        string="Model",
        help="Optional technical model filter (exact match). Applied only when mail.activity.type has a res_model field.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.mail.activity.type.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidates", compute="_compute_candidate_count")
    has_category_field = fields.Boolean(string="Category Field Available", compute="_compute_field_flags")
    has_res_model_field = fields.Boolean(string="Model Field Available", compute="_compute_field_flags")

    @api.model
    def _selection_category(self):
        type_model = self.env["mail.activity.type"]
        if "category" in type_model._fields:
            return list(type_model._fields["category"].selection)
        return []

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    def _compute_field_flags(self):
        type_model = self.env["mail.activity.type"]
        has_category = "category" in type_model._fields
        has_res_model = "res_model" in type_model._fields
        for wizard in self:
            wizard.has_category_field = has_category
            wizard.has_res_model_field = has_res_model

    def _get_cutoff_date(self):
        self.ensure_one()
        if self.threshold_days < 0:
            raise UserError(_("The threshold must be zero or a positive number of days."))
        return fields.Date.subtract(fields.Date.context_today(self), days=self.threshold_days)

    def _get_type_domain(self):
        self.ensure_one()
        type_model = self.env["mail.activity.type"]
        domain = []
        if "active" in type_model._fields:
            domain.append(("active", "=", True))
        if self.category and "category" in type_model._fields:
            domain.append(("category", "=", self.category))
        if self.res_model and "res_model" in type_model._fields:
            domain.append(("res_model", "=", self.res_model.strip()))
        return domain

    def _get_activity_date_fields(self):
        activity_model = self.env["mail.activity"]
        candidates = ["date_deadline", "write_date", "create_date"]
        return [name for name in candidates if name in activity_model._fields]

    def _get_recent_activity_type_ids(self, type_ids, cutoff):
        """Return set of activity type IDs that have recent activity at/after cutoff.

        Defensive: considers date_deadline, write_date and create_date when present.
        Any recent signal blocks archiving.
        """
        if not type_ids:
            return set()
        activity_model = self.env["mail.activity"]
        date_fields = self._get_activity_date_fields()
        recent_ids = set()
        cutoff_date = cutoff
        cutoff_dt = fields.Datetime.to_datetime(cutoff_date)
        for field_name in date_fields:
            field = activity_model._fields[field_name]
            value = cutoff_dt if field.type == "datetime" else cutoff_date
            domain = [("activity_type_id", "in", list(type_ids)), (field_name, ">=", value)]
            groups = activity_model._read_group(domain=domain, groupby=["activity_type_id"], aggregates=["__count"])
            for activity_type, _count in groups:
                if activity_type:
                    recent_ids.add(activity_type.id)
        return recent_ids

    def _get_any_activity_type_ids(self, type_ids):
        """Return set of activity type IDs that have at least one mail.activity."""
        if not type_ids:
            return set()
        activity_model = self.env["mail.activity"]
        groups = activity_model._read_group(
            domain=[("activity_type_id", "in", list(type_ids))],
            groupby=["activity_type_id"],
            aggregates=["__count"],
        )
        return {activity_type.id for activity_type, _count in groups if activity_type}

    def _get_last_activity_map(self, type_ids):
        """Return {activity_type_id: last_date} using available date fields."""
        if not type_ids:
            return {}
        activity_model = self.env["mail.activity"]
        date_fields = self._get_activity_date_fields()
        result = {}
        for field_name in date_fields:
            agg = "%s:max" % field_name
            groups = activity_model._read_group(
                domain=[("activity_type_id", "in", list(type_ids)), (field_name, "!=", False)],
                groupby=["activity_type_id"],
                aggregates=[agg],
            )
            for activity_type, max_value in groups:
                if not activity_type or not max_value:
                    continue
                if hasattr(max_value, "date"):
                    max_date = max_value.date()
                else:
                    max_date = max_value
                current = result.get(activity_type.id)
                if not current or max_date > current:
                    result[activity_type.id] = max_date
        return result

    def _find_candidates(self):
        self.ensure_one()
        cutoff = self._get_cutoff_date()
        type_model = self.env["mail.activity.type"]
        domain = self._get_type_domain()
        activity_types = type_model.search(domain)
        if not activity_types:
            return [], cutoff

        type_ids = set(activity_types.ids)
        used_type_ids = self._get_any_activity_type_ids(type_ids)
        recent_type_ids = self._get_recent_activity_type_ids(type_ids, cutoff)
        last_activity_map = self._get_last_activity_map(type_ids)

        candidates = []
        for activity_type in activity_types:
            if activity_type.id in recent_type_ids:
                continue
            last_date = last_activity_map.get(activity_type.id)
            if activity_type.id in used_type_ids:
                reason = "stale"
            else:
                if not self.include_never_used:
                    continue
                reason = "never_used"
            candidates.append((activity_type, last_date, reason))
        return candidates, cutoff

    def action_preview(self):
        self.ensure_one()
        candidates, cutoff = self._find_candidates()
        self.line_ids = [(5, 0, 0)]
        lines_vals = []
        for activity_type, last_date, reason in candidates:
            vals = {
                "wizard_id": self.id,
                "activity_type_id": activity_type.id,
                "last_activity_date": last_date,
                "reason": reason,
                "selected": True,
            }
            if "category" in activity_type._fields:
                vals["category"] = activity_type.category
            if "res_model" in activity_type._fields:
                vals["res_model"] = activity_type.res_model
            lines_vals.append((0, 0, vals))
        self.line_ids = lines_vals
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context, preview_cutoff=str(cutoff)),
        }

    def _recheck_type_is_still_stale(self, activity_type, cutoff):
        """Server-side recheck before archive: type must still be active and have no recent activity."""
        self.ensure_one()
        type_model = self.env["mail.activity.type"]
        if not activity_type.exists():
            return False, _("Activity type no longer exists.")
        if "active" in type_model._fields and not activity_type.active:
            return False, _("Activity type is already archived.")

        activity_model = self.env["mail.activity"]
        base_domain = [("activity_type_id", "=", activity_type.id)]
        has_any = activity_model.search_count(base_domain, limit=1)

        cutoff_date = cutoff
        cutoff_dt = fields.Datetime.to_datetime(cutoff_date)
        date_fields = self._get_activity_date_fields()
        for field_name in date_fields:
            field = activity_model._fields[field_name]
            value = cutoff_dt if field.type == "datetime" else cutoff_date
            recent = activity_model.search_count(base_domain + [(field_name, ">=", value)], limit=1)
            if recent:
                return False, _("Recent activity found on or after cutoff.")

        if not has_any and not self.include_never_used:
            return False, _("Never-used activity types are excluded by the current filter.")
        return True, ""

    def action_archive_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("Please select at least one activity type to archive."))

        type_model = self.env["mail.activity.type"]
        if "active" not in type_model._fields:
            raise UserError(_("The mail.activity.type model does not support archiving (active field missing)."))

        cutoff = self._get_cutoff_date()
        archived = type_model.browse()
        skipped_details = []
        for line in selected:
            activity_type = line.activity_type_id
            ok, reason = self._recheck_type_is_still_stale(activity_type, cutoff)
            if not ok:
                name = activity_type.display_name or str(line.activity_type_id.id)
                skipped_details.append(_("- %s (ID %s): %s") % (name, activity_type.id or line.activity_type_id.id, reason))
                continue
            # Archive is reversible (active=False). Server-side recheck done above.
            activity_type.write({"active": False})
            archived |= activity_type

        detail_lines = []
        if archived:
            detail_lines.append(_("Archived activity types:"))
            for activity_type in archived:
                detail_lines.append(_("- %s (ID %s)") % (activity_type.display_name, activity_type.id))
        if skipped_details:
            detail_lines.append(_("Skipped activity types:"))
            detail_lines.extend(skipped_details)
        if not detail_lines:
            detail_lines.append(_("No activity type was archived."))

        self.env["ninassofts.stale.mail.activity.type.cleanup.log"].create(
            {
                "run_date": fields.Datetime.now(),
                "user_id": self.env.user.id,
                "threshold_days": self.threshold_days,
                "include_never_used": self.include_never_used,
                "category_filter": self.category or False,
                "res_model_filter": self.res_model or False,
                "total_candidates": len(self.line_ids),
                "archived_count": len(archived),
                "skipped_count": len(selected) - len(archived),
                "detail": "\n".join(detail_lines),
            }
        )

        next_action = self.action_preview()
        message = _("%s activity type(s) archived, %s skipped.") % (len(archived), len(selected) - len(archived))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Mail Activity Type Cleanup"),
                "message": message,
                "type": "warning" if (len(selected) - len(archived)) else "success",
                "sticky": False,
                "next": next_action,
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Activity Type ID",
            "Activity Type Name",
            "Category",
            "Model",
            "Last Activity Date",
            "Reason",
            "Selected",
        ])
        reason_labels = {
            "never_used": _("Never Used"),
            "stale": _("No Recent Activity"),
        }
        for line in self.line_ids:
            writer.writerow([
                line.activity_type_id.id or "",
                line.activity_type_display_name or "",
                line.category or "",
                line.res_model or "",
                line.last_activity_date or "",
                reason_labels.get(line.reason, line.reason or ""),
                _("Yes") if line.selected else _("No"),
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_mail_activity_types_preview.csv"
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": content,
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "text/csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


class StaleMailActivityTypeCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.mail.activity.type.cleanup.wizard.line"
    _description = "Stale Mail Activity Type Cleanup Wizard Line"
    _order = "last_activity_date asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.mail.activity.type.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    activity_type_id = fields.Many2one(
        comodel_name="mail.activity.type",
        string="Activity Type",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    activity_type_display_name = fields.Char(
        related="activity_type_id.display_name",
        string="Name",
        readonly=True,
    )
    category = fields.Char(string="Category", readonly=True)
    res_model = fields.Char(string="Model", readonly=True)
    last_activity_date = fields.Date(string="Last Activity", readonly=True)
    reason = fields.Selection(
        selection=[
            ("never_used", "Never Used"),
            ("stale", "No Recent Activity"),
        ],
        string="Reason",
        readonly=True,
    )
    selected = fields.Boolean(string="Archive", default=True)

