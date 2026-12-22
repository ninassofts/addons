import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StaleCrmLostReasonCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.crm.lost.reason.cleanup.wizard"
    _description = "Stale CRM Lost Reason Cleanup Wizard"

    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.crm.lost.reason.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    total_found = fields.Integer(
        string="Unused Reasons Found",
        compute="_compute_total_found",
    )
    selected_count = fields.Integer(
        string="Selected",
        compute="_compute_total_found",
    )
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_total_found(self):
        for wizard in self:
            wizard.total_found = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can run the stale CRM lost reason cleanup."))

    def _get_reason_model(self):
        self._check_admin_access()
        if "crm.lost.reason" not in self.env:
            raise UserError(_("The CRM lost reason model (crm.lost.reason) is not available."))
        return self.env["crm.lost.reason"]

    def _get_lead_model(self):
        if "crm.lead" not in self.env:
            raise UserError(_("The CRM lead model (crm.lead) is not available."))
        lead_model = self.env["crm.lead"]
        if "lost_reason_id" not in lead_model._fields:
            raise UserError(
                _("The crm.lead model does not have a 'lost_reason_id' field. "
                  "This module is not compatible with the current CRM schema.")
            )
        return lead_model

    def _get_unused_reasons(self):
        reason_model = self._get_reason_model()
        lead_model = self._get_lead_model()
        has_active = "active" in reason_model._fields
        reasons = reason_model.with_context(active_test=False).search([], order="name asc, id asc")
        unused = []
        for reason in reasons:
            lead_count = lead_model.with_context(active_test=False).search_count(
                [("lost_reason_id", "=", reason.id)]
            )
            if lead_count == 0:
                action = "archive" if has_active else "unlink"
                unused.append(
                    {
                        "reason_id": reason.id,
                        "reason_name": reason.display_name,
                        "lead_count": lead_count,
                        "suggested_action": action,
                        "is_active": bool(reason.active) if has_active else True,
                        "selected": True,
                    }
                )
        return unused

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()
        unused = self._get_unused_reasons()
        self.line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in unused]
        self.scanned = True
        self.export_file = False
        self.export_filename = False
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
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run the scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            ["Reason ID", "Reason Name", "Active", "Linked Leads", "Suggested Action", "Selected"]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.reason_id.id or "",
                    line.reason_name or "",
                    "yes" if line.is_active else "no",
                    line.lead_count,
                    line.suggested_action,
                    "yes" if line.selected else "no",
                ]
            )

        content = output.getvalue().encode("utf-8-sig")
        filename = "stale_crm_lost_reasons_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write(
            {
                "export_file": base64.b64encode(content),
                "export_filename": filename,
            }
        )
        return self._action_reload()

    def _cleanup_reason(self, reason, has_active, lead_model, log_model):
        """Safely clean one unused reason. Returns action_taken string."""
        reason_name = reason.display_name
        lead_count = lead_model.with_context(active_test=False).search_count(
            [("lost_reason_id", "=", reason.id)]
        )
        if lead_count > 0:
            log_model.create(
                {
                    "name": _("Skipped: %s") % reason_name,
                    "user_id": self.env.user.id,
                    "reason_id": reason.id,
                    "reason_name": reason_name,
                    "action_taken": "skipped",
                    "details": _(
                        "Server-side recheck found %s linked lead(s). No action taken."
                    ) % lead_count,
                }
            )
            return "skipped"

        if has_active:
            if reason.active:
                reason.write({"active": False})
                action_taken = "archive"
                details = _("Archived unused lost reason (no linked leads).")
            else:
                action_taken = "skipped"
                details = _("Lost reason was already archived and has no linked leads; no change.")
        else:
            # No active field: unlink only after server-side recheck.
            reason.unlink()
            reason = False
            action_taken = "unlink"
            details = _("Deleted unused lost reason (no linked leads, no active field).")

        log_model.create(
            {
                "name": _("Cleanup: %s") % reason_name,
                "user_id": self.env.user.id,
                "reason_id": reason.id if reason else False,
                "reason_name": reason_name,
                "action_taken": action_taken,
                "details": details,
            }
        )
        return action_taken

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before cleaning up."))

        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("No lines selected for cleanup."))

        reason_model = self._get_reason_model()
        lead_model = self._get_lead_model()
        has_active = "active" in reason_model._fields
        log_model = self.env["ninassofts.stale.crm.lost.reason.cleanup.log"]

        cleaned = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            reason = line.reason_id.exists()
            reason_name = line.reason_name or (reason.display_name if reason else _("(missing)"))
            if not reason:
                log_model.create(
                    {
                        "name": _("Skipped: %s") % reason_name,
                        "user_id": self.env.user.id,
                        "reason_name": reason_name,
                        "action_taken": "skipped",
                        "details": _("The lost reason no longer exists."),
                    }
                )
                skipped += 1
                continue

            try:
                with self.env.cr.savepoint():
                    action_taken = self._cleanup_reason(reason, has_active, lead_model, log_model)
                if action_taken in ("archive", "unlink"):
                    cleaned += 1
                else:
                    skipped += 1
            except Exception as exc:
                errors += 1
                log_model.create(
                    {
                        "name": _("Error: %s") % reason_name,
                        "user_id": self.env.user.id,
                        "reason_id": reason.id if reason.exists() else False,
                        "reason_name": reason_name,
                        "action_taken": "error",
                        "details": _("Cleanup failed: %s") % str(exc),
                    }
                )

        # Refresh preview after cleanup.
        self.action_scan()

        message = _(
            "Cleanup completed. Cleaned: %(cleaned)s, Skipped: %(skipped)s, Errors: %(errors)s.",
            cleaned=cleaned,
            skipped=skipped,
            errors=errors,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale CRM Lost Reason Cleanup"),
                "message": message,
                "type": "warning" if errors else "success",
                "sticky": bool(errors),
                "next": self._action_reload(),
            },
        }

    @api.model
    def cron_cleanup_unused_lost_reasons(self):
        """Cron entry point (disabled by default). Safely cleans unused lost reasons."""
        if "crm.lost.reason" not in self.env or "crm.lead" not in self.env:
            return
        lead_model = self.env["crm.lead"]
        if "lost_reason_id" not in lead_model._fields:
            return
        reason_model = self.env["crm.lost.reason"]
        has_active = "active" in reason_model._fields
        log_model = self.env["ninassofts.stale.crm.lost.reason.cleanup.log"]
        reasons = reason_model.with_context(active_test=False).search([], order="id asc")
        for reason in reasons:
            lead_count = lead_model.with_context(active_test=False).search_count(
                [("lost_reason_id", "=", reason.id)]
            )
            if lead_count != 0:
                continue
            try:
                with self.env.cr.savepoint():
                    self._cleanup_reason(reason, has_active, lead_model, log_model)
            except Exception:
                # Error is logged per-reason when possible; continue with next reason.
                continue


class StaleCrmLostReasonCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.crm.lost.reason.cleanup.wizard.line"
    _description = "Stale CRM Lost Reason Cleanup Wizard Line"
    _order = "reason_name asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.crm.lost.reason.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    reason_id = fields.Many2one(
        comodel_name="crm.lost.reason",
        string="Lost Reason",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    reason_name = fields.Char(string="Reason Name", readonly=True)
    lead_count = fields.Integer(string="Linked Leads", readonly=True)
    suggested_action = fields.Selection(
        selection=[
            ("archive", "Archive"),
            ("unlink", "Delete"),
        ],
        string="Suggested Action",
        readonly=True,
    )
    is_active = fields.Boolean(string="Active", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
