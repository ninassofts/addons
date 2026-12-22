# -*- coding: utf-8 -*-
# Best-effort port to Odoo 20.0 from 18.0.
# TODO(20.0): Validate against Odoo 20 source/runtime:
# - mail.activity.action_feedback/action_done signature and behavior.
# - has_group/has_groups API on res.users (access check).
# - ir.actions.act_url / web content download route for binary export.
# - TransientModel cleanup semantics for wizard lines.
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import format_date


class OverdueActivityCleanupWizard(models.TransientModel):
    _name = "ninassofts.overdue.activity.cleanup.wizard"
    _description = "Overdue Activity Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Overdue Threshold (Days)",
        default=90,
        required=True,
        help="Activities with a deadline older than today minus this number of days are considered overdue candidates.",
    )
    assigned_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Assigned User",
        domain="['|', ('active', '=', True), ('active', '=', False)]",
        help="Optional filter on the activity assignee.",
    )
    only_archived_assignee = fields.Boolean(
        string="Only Archived Assignees",
        help="When enabled, only activities assigned to archived users are included.",
    )
    model_ids = fields.Many2many(
        comodel_name="ir.model",
        string="Models",
        domain=[("transient", "=", False)],
        help="Optional filter. Leave empty to include all models with overdue activities.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.overdue.activity.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidate Count", compute="_compute_candidate_count")
    processed_count = fields.Integer(string="Last Processed Count", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)
    notes = fields.Text(string="Notes", readonly=True)

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    # ------------------------------------------------------------------
    # Security / helpers
    # ------------------------------------------------------------------
    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only system administrators can use Overdue Activity Cleanup."))
        # Model-level ACL is also enforced, but we recheck explicitly on actions.
        self.check_access_rights("read")
        self.check_access_rights("write")

    def _get_cutoff_date_safe(self):
        self.ensure_one()
        if self.threshold_days < 0:
            raise UserError(_("The overdue threshold must be zero or greater."))
        today = fields.Date.context_today(self)
        return fields.Date.subtract(today, days=self.threshold_days)

    def _build_domain(self):
        self.ensure_one()
        cutoff = self._get_cutoff_date_safe()
        domain = [("date_deadline", "<", cutoff)]
        if self.assigned_user_id:
            domain.append(("user_id", "=", self.assigned_user_id.id))
        if self.only_archived_assignee:
            domain.append(("user_id.active", "=", False))
        if self.model_ids:
            model_names = self.model_ids.mapped("model")
            domain.append(("res_model", "in", model_names))
        return domain

    def _domain_summary(self):
        self.ensure_one()
        parts = [
            _("Threshold: %s day(s)") % self.threshold_days,
            _("Cutoff: before %s") % format_date(self.env, self._get_cutoff_date_safe()),
        ]
        if self.assigned_user_id:
            parts.append(_("Assigned user: %s") % self.assigned_user_id.display_name)
        if self.only_archived_assignee:
            parts.append(_("Only archived assignees: yes"))
        if self.model_ids:
            parts.append(_("Models: %s") % ", ".join(self.model_ids.mapped("model")))
        else:
            parts.append(_("Models: all"))
        return " | ".join(parts)

    def _get_activity_res_name(self, activity):
        # mail.activity provides res_name (computed) in standard Odoo; use it when present.
        res_name = getattr(activity, "res_name", False)
        if res_name:
            return res_name
        model = activity.res_model
        res_id = activity.res_id
        if model and res_id and model in self.env:
            try:
                record = self.env[model].browse(res_id).exists()
                return record.display_name if record else _("(missing record)")
            except Exception:
                return _("(unavailable)")
        return _("(unavailable)")

    def _get_selected_overdue_activities(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one activity line."))

        activities = selected_lines.mapped("activity_id").exists()
        if not activities:
            raise UserError(_("The selected activities no longer exist. Please compute the preview again."))

        # Server-side recheck: only overdue activities matching current filters can be processed.
        domain = self._build_domain()
        domain.append(("id", "in", activities.ids))
        allowed = self.env["mail.activity"].search(domain)
        missing = activities - allowed
        if missing:
            raise UserError(
                _(
                    "%s selected activit(y/ies) are no longer eligible (not overdue anymore or outside current filters). "
                    "Please compute the preview again."
                )
                % len(missing)
            )
        return allowed

    def _create_log(self, action_type, candidate_count, processed_count, notes=""):
        self.ensure_one()
        self.env["ninassofts.overdue.activity.cleanup.log"].create(
            {
                "mode": "manual",
                "action_type": action_type,
                "threshold_days": self.threshold_days,
                "domain_summary": self._domain_summary(),
                "candidate_count": candidate_count,
                "processed_count": processed_count,
                "notes": notes or "",
                "user_id": self.env.user.id,
            }
        )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _refresh_preview(self, log_preview=False):
        self.ensure_one()
        domain = self._build_domain()
        # Limit preview to keep the wizard responsive; log the cap.
        limit = 2000
        activities = self.env["mail.activity"].search(domain, order="date_deadline asc, id asc", limit=limit + 1)
        capped = len(activities) > limit
        if capped:
            activities = activities[:limit]

        commands = [(5, 0, 0)]
        for activity in activities:
            commands.append(
                (
                    0,
                    0,
                    {
                        "activity_id": activity.id,
                        "res_model": activity.res_model or "",
                        "res_name": self._get_activity_res_name(activity),
                        "activity_type_id": activity.activity_type_id.id if activity.activity_type_id else False,
                        "user_id": activity.user_id.id if activity.user_id else False,
                        "date_deadline": activity.date_deadline,
                        "summary": activity.summary or "",
                        "selected": True,
                    },
                )
            )

        notes = self._domain_summary()
        if capped:
            notes = _("%s | Preview capped at %s activities. Refine filters to process in batches.") % (notes, limit)

        self.write(
            {
                "line_ids": commands,
                "export_file": False,
                "export_filename": False,
                "notes": notes,
            }
        )
        if log_preview:
            self._create_log(
                action_type="preview",
                candidate_count=len(activities),
                processed_count=0,
                notes=_("Preview computed. Capped: %s") % ("yes" if capped else "no"),
            )
        return len(activities), capped

    def action_compute_preview(self):
        self.ensure_one()
        self._check_admin_access()
        self.write({"processed_count": 0})
        self._refresh_preview(log_preview=True)
        return self._reload_action()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no preview to export. Please compute the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Activity ID",
                "Model",
                "Record ID",
                "Record Name",
                "Activity Type",
                "Assigned User",
                "Assignee Active",
                "Deadline",
                "Summary",
                "Selected",
            ]
        )
        for line in self.line_ids:
            activity = line.activity_id
            writer.writerow(
                [
                    activity.id or "",
                    line.res_model or "",
                    activity.res_id or "",
                    line.res_name or "",
                    line.activity_type_id.display_name if line.activity_type_id else "",
                    line.user_id.display_name if line.user_id else "",
                    "yes" if line.user_id.active else "no" if line.user_id else "",
                    line.date_deadline or "",
                    line.summary or "",
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "overdue_activity_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"export_file": content, "export_filename": filename})
        self._create_log(
            action_type="export",
            candidate_count=len(self.line_ids),
            processed_count=0,
            notes=_("CSV exported (%s lines).") % len(self.line_ids),
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=export_file&filename_field=export_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def action_mark_done(self):
        self.ensure_one()
        self._check_admin_access()
        activities = self._get_selected_overdue_activities()
        feedback = _("Cleaned up (Overdue Activity Cleanup)")

        done_count = 0
        errors = []
        # Process individually to isolate failures and keep batch-safe behavior.
        for activity in activities:
            try:
                with self.env.cr.savepoint():
                    if hasattr(activity, "action_feedback"):
                        # Odoo 18 signature supports feedback=...; keep call explicit.
                        activity.action_feedback(feedback=feedback)
                    elif hasattr(activity, "action_done"):
                        activity.action_done()
                    else:
                        raise UserError(_("This Odoo version does not support marking activities as done."))
                done_count += 1
            except Exception as exc:
                errors.append(_("Activity %s: %s") % (activity.id, exc))

        self.write({"processed_count": done_count})
        note = _("Marked as done: %s/%s.") % (done_count, len(activities))
        if errors:
            note = "%s %s" % (note, _("Errors: %s") % " | ".join(errors[:10]))
        self._create_log(
            action_type="done",
            candidate_count=len(self.line_ids),
            processed_count=done_count,
            notes=note,
        )
        # Refresh preview to reflect remaining activities (no extra preview log).
        self._refresh_preview(log_preview=False)
        if errors:
            note = "%s %s" % (note, _("Review errors in the log/notes."))
        # Preserve action summary in notes after refresh.
        self.write({"notes": note})
        return self._reload_action()

    def action_cancel_activities(self):
        self.ensure_one()
        self._check_admin_access()
        activities = self._get_selected_overdue_activities()

        # Cancel in standard Odoo mail.activity is implemented as unlink.
        # We only allow it after explicit selection + server-side overdue recheck.
        cancelled_ids = []
        errors = []
        for activity in activities:
            try:
                with self.env.cr.savepoint():
                    activity_id = activity.id
                    activity.unlink()
                cancelled_ids.append(activity_id)
            except Exception as exc:
                errors.append(_("Activity %s: %s") % (activity.id, exc))

        count = len(cancelled_ids)
        self.write({"processed_count": count})
        note = _("Cancelled (unlinked) activities: %s (IDs: %s)") % (count, ", ".join(map(str, cancelled_ids[:50])))
        if errors:
            note = "%s %s" % (note, _("Errors: %s") % " | ".join(errors[:10]))
        self._create_log(
            action_type="cancel",
            candidate_count=len(self.line_ids),
            processed_count=count,
            notes=note,
        )
        self._refresh_preview(log_preview=False)
        if errors:
            note = "%s %s" % (note, _("Review errors in the log/notes."))
        # Preserve action summary in notes after refresh.
        self.write({"notes": note})
        return self._reload_action()

    def action_reset(self):
        self.ensure_one()
        self._check_admin_access()
        self.write(
            {
                "assigned_user_id": False,
                "only_archived_assignee": False,
                "model_ids": [(5, 0, 0)],
                "line_ids": [(5, 0, 0)],
                "processed_count": 0,
                "export_file": False,
                "export_filename": False,
                "notes": False,
                "threshold_days": 90,
            }
        )
        return self._reload_action()

    def _reload_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }


class OverdueActivityCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.overdue.activity.cleanup.wizard.line"
    _description = "Overdue Activity Cleanup Wizard Line"
    _order = "date_deadline asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.overdue.activity.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Select", default=True)
    activity_id = fields.Many2one(
        comodel_name="mail.activity",
        string="Activity",
        required=True,
        ondelete="cascade",
        readonly=True,
        index=True,
    )
    res_model = fields.Char(string="Model", readonly=True)
    res_name = fields.Char(string="Record", readonly=True)
    activity_type_id = fields.Many2one(
        comodel_name="mail.activity.type",
        string="Activity Type",
        readonly=True,
        ondelete="set null",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Assigned To",
        readonly=True,
        ondelete="set null",
    )
    date_deadline = fields.Date(string="Deadline", readonly=True)
    summary = fields.Char(string="Summary", readonly=True)
