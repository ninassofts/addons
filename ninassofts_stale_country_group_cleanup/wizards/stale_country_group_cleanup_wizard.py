import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleCountryGroupCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.country.group.cleanup.wizard"
    _description = "Stale Country Group Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.country.group.cleanup.wizard.line",
        "wizard_id",
        string="Stale Country Groups",
    )
    total_scanned = fields.Integer(string="Groups Scanned", readonly=True)
    stale_count = fields.Integer(string="Stale Groups", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)
    summary = fields.Text(string="Summary", readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        scan_vals = self._build_scan_vals()
        # Only populate scan fields when they are requested/defaulted.
        for key, value in scan_vals.items():
            if key in fields_list or key not in res:
                res[key] = value
        return res

    @api.model
    def _build_scan_vals(self):
        log_model = self.env["ninassofts.stale.country.group.cleanup.log"]
        groups = self.env["res.country.group"].search([])
        reference_fields = log_model._get_country_group_reference_fields()
        stale_lines = []
        for group in groups:
            linked_count, linked_models = log_model._count_country_group_references(
                group.id, reference_fields=reference_fields
            )
            if linked_count:
                continue
            has_active = "active" in group._fields
            stale_lines.append(
                (
                    0,
                    0,
                    {
                        "country_group_id": group.id,
                        "country_group_name": group.name or _("(Unnamed)"),
                        "country_count": len(group.country_ids),
                        "linked_record_count": 0,
                        "linked_models": linked_models or "",
                        "recommended_action": "archive" if has_active else "unlink",
                        "selected": True,
                        "block_reason": "",
                    },
                )
            )
        summary = _(
            "Scanned %s country group(s). %s stale group(s) with no linked records were found."
        ) % (len(groups), len(stale_lines))
        return {
            "line_ids": stale_lines,
            "total_scanned": len(groups),
            "stale_count": len(stale_lines),
            "summary": summary,
            "export_file": False,
            "export_filename": False,
        }

    def action_scan(self):
        self.ensure_one()
        self.write(self._build_scan_vals())
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no stale country group to export."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Country Group ID",
                "Country Group",
                "Countries In Group",
                "Linked Records",
                "Linked Models",
                "Recommended Action",
                "Selected",
                "Block Reason",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.country_group_id_res or (line.country_group_id.id if line.country_group_id else ""),
                    line.country_group_name or "",
                    line.country_count,
                    line.linked_record_count,
                    line.linked_models or "",
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                    line.block_reason or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_country_groups_preview.csv"
        self.write({"export_file": content, "export_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/?model=%s&id=%s&field=export_file"
                "&filename_field=export_filename&download=true"
            )
            % (self._name, self.id),
            "target": "self",
        }

    def action_cleanup_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("Please select at least one stale country group to clean."))

        log_model = self.env["ninassofts.stale.country.group.cleanup.log"]
        reference_fields = log_model._get_country_group_reference_fields()
        cleaned = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            group = line.country_group_id.exists()
            if not group:
                log_model.create(
                    {
                        "country_group_name": line.country_group_name or _("(Missing)"),
                        "country_group_id_res": line.country_group_id_res or 0,
                        "linked_record_count": line.linked_record_count,
                        "linked_models": line.linked_models,
                        "action_taken": "none",
                        "status": "skipped",
                        "message": _("Skipped: country group no longer exists."),
                        "user_id": self.env.user.id,
                    }
                )
                line.write(
                    {
                        "selected": False,
                        "recommended_action": "blocked",
                        "block_reason": _("Country group no longer exists."),
                    }
                )
                skipped += 1
                continue

            log = log_model._cleanup_group_if_stale(
                group,
                reference_fields=reference_fields,
                source="wizard",
            )
            if log.status == "done":
                cleaned += 1
                line.write({"selected": False})
            elif log.status == "error":
                errors += 1
                line.write(
                    {
                        "selected": False,
                        "recommended_action": "blocked",
                        "block_reason": log.message or _("Cleanup failed."),
                    }
                )
            else:
                skipped += 1
                line.write(
                    {
                        "selected": False,
                        "recommended_action": "blocked",
                        "linked_record_count": log.linked_record_count,
                        "linked_models": log.linked_models,
                        "block_reason": log.message or _("Skipped during recheck."),
                    }
                )

        # Refresh preview to reflect current state.
        scan_vals = self._build_scan_vals()
        scan_vals["summary"] = _(
            "Cleanup finished: %s cleaned, %s skipped, %s error(s). %s"
        ) % (cleaned, skipped, errors, scan_vals.get("summary", ""))
        self.write(scan_vals)
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class StaleCountryGroupCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.country.group.cleanup.wizard.line"
    _description = "Stale Country Group Cleanup Wizard Line"
    _order = "country_group_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.country.group.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    country_group_id = fields.Many2one(
        "res.country.group",
        string="Country Group",
        readonly=True,
        ondelete="set null",
    )
    country_group_id_res = fields.Integer(
        string="Country Group ID",
        related="country_group_id.id",
        readonly=True,
        store=True,
    )
    country_group_name = fields.Char(string="Name", readonly=True)
    country_count = fields.Integer(string="Countries", readonly=True)
    linked_record_count = fields.Integer(string="Linked Records", readonly=True)
    linked_models = fields.Text(string="Linked Models", readonly=True)
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("unlink", "Delete"),
            ("blocked", "Blocked"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select")
    block_reason = fields.Char(string="Block Reason", readonly=True)
