import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleUtmMediumCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.utm.medium.cleanup.wizard"
    _description = "Stale UTM Medium Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.utm.medium.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    total_mediums = fields.Integer(string="Total Mediums", readonly=True)
    eligible_count = fields.Integer(string="Eligible (Unused)", readonly=True)
    cleaned_count = fields.Integer(string="Cleaned", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)
    notes = fields.Text(
        string="Notes",
        readonly=True,
        default=lambda self: _(
            "Dry-run preview scans utm.medium records and lists those with no linked records. "
            "Cleanup is server-side rechecked before archive/delete."
        ),
    )

    def _get_log_model(self):
        return self.env["ninassofts.stale.utm.medium.cleanup.log"]

    def action_scan(self):
        self.ensure_one()
        log_model = self._get_log_model()
        mediums = self.env["utm.medium"].search([])
        lines = []
        eligible = 0
        for medium in mediums:
            ref_count, ref_details = log_model._count_medium_references(medium)
            is_eligible = ref_count == 0
            if not is_eligible:
                continue
            if "active" in medium._fields:
                recommended_action = "archive"
            else:
                recommended_action = "unlink"
            lines.append(
                (
                    0,
                    0,
                    {
                        "medium_id": medium.id,
                        "medium_name": medium.display_name,
                        "reference_count": ref_count,
                        "reference_details": ref_details,
                        "eligible": True,
                        "selected": True,
                        "recommended_action": recommended_action,
                        "status": _("Eligible for cleanup."),
                    },
                )
            )
            eligible += 1

        self.write(
            {
                "line_ids": [(5, 0, 0)] + lines,
                "scanned": True,
                "total_mediums": len(mediums),
                "eligible_count": eligible,
                "cleaned_count": 0,
                "export_file": False,
                "export_filename": False,
            }
        )
        return self._action_reopen()

    def action_cleanup_selected(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before cleanup."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.eligible and l.medium_id)
        if not selected_lines:
            raise UserError(_("No eligible medium selected for cleanup."))

        log_model = self._get_log_model()
        cleaned = 0
        for line in selected_lines:
            medium = line.medium_id.exists()
            if not medium:
                line.write({"status": _("Skipped: medium no longer exists."), "selected": False, "eligible": False})
                log_model._log_action(
                    self.env["utm.medium"].browse(),
                    {
                        "medium_name": line.medium_name or _("Unknown"),
                        "action_taken": "skip",
                        "result": "skipped",
                        "reference_count": 0,
                        "details": _("Skipped: medium no longer exists."),
                    },
                )
                continue

            try:
                payload = log_model._cleanup_one_medium(medium)
            except Exception as exc:
                payload = {
                    "medium_name": medium.display_name,
                    "action_taken": "skip",
                    "result": "error",
                    "reference_count": 0,
                    "details": _("Error during cleanup: %s") % str(exc),
                }

            log_model._log_action(medium, payload)

            status = payload.get("details", "")
            is_done = payload.get("result") == "done"
            line.write(
                {
                    "status": status,
                    "eligible": False if is_done else line.eligible,
                    "selected": False,
                    "reference_count": payload.get("reference_count", line.reference_count),
                    "reference_details": status,
                    "recommended_action": payload.get("action_taken", line.recommended_action),
                }
            )
            if is_done:
                cleaned += 1

        self.write({"cleaned_count": cleaned})
        return self._action_reopen()

    def action_export_csv(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before exporting."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "medium_id",
                "medium_name",
                "reference_count",
                "reference_details",
                "eligible",
                "selected",
                "recommended_action",
                "status",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.medium_id.id or "",
                    line.medium_name or "",
                    line.reference_count,
                    line.reference_details or "",
                    "yes" if line.eligible else "no",
                    "yes" if line.selected else "no",
                    line.recommended_action or "",
                    line.status or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_utm_medium_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"export_file": content, "export_filename": filename})
        return self._action_reopen()

    def _action_reopen(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class StaleUtmMediumCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.utm.medium.cleanup.wizard.line"
    _description = "Stale UTM Medium Cleanup Wizard Line"
    _order = "medium_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.utm.medium.cleanup.wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    medium_id = fields.Many2one("utm.medium", string="UTM Medium", readonly=True, ondelete="set null")
    medium_name = fields.Char(string="Medium Name", readonly=True)
    reference_count = fields.Integer(string="References", readonly=True)
    reference_details = fields.Text(string="Reference Details", readonly=True)
    eligible = fields.Boolean(string="Eligible", readonly=True)
    selected = fields.Boolean(string="Select")
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("unlink", "Delete"),
            ("skip", "Skip"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    status = fields.Text(string="Status", readonly=True)
