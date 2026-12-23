import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleProjectTaskTypeCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.project.task.type.cleanup.wizard"
    _description = "Stale Project Task Stage Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.project.task.type.cleanup.wizard.line",
        "wizard_id",
        string="Candidate Stages",
    )
    candidate_count = fields.Integer(
        string="Candidate Count",
        compute="_compute_candidate_count",
    )
    scanned = fields.Boolean(string="Scanned")
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.model
    def _get_reference_fields(self):
        """Return list of (model_name, field_name, field_type) referencing project.task.type."""
        fields_found = []
        for model_name, model in self.env.registry.items():
            if model_name.startswith("ninassofts.stale.project.task.type.cleanup."):
                continue
            if model._transient:
                continue
            if model_name not in self.env:
                continue
            env_model = self.env[model_name]
            if not env_model._auto:
                continue
            for field_name, field in env_model._fields.items():
                if getattr(field, "comodel_name", None) != "project.task.type":
                    continue
                if field.type not in ("many2one", "many2many"):
                    continue
                # project_ids on stage itself is handled explicitly.
                if model_name == "project.task.type":
                    continue
                if not field.store:
                    continue
                fields_found.append((model_name, field_name, field.type))
        # Ensure explicit task.stage_id is present if it exists.
        if "project.task" in self.env:
            task_model = self.env["project.task"]
            if "stage_id" in task_model._fields:
                key = ("project.task", "stage_id", task_model._fields["stage_id"].type)
                if key not in fields_found:
                    fields_found.append(key)
        return fields_found

    @api.model
    def _get_stage_reference_info(self, stage):
        """Return reference info dict for a single stage."""
        info = {
            "count": 0,
            "details": [],
            "project_count": 0,
            "task_count": 0,
        }
        # Explicit: project_ids on the stage itself.
        if "project_ids" in stage._fields:
            project_count = len(stage.project_ids)
            if project_count:
                info["project_count"] = project_count
                info["count"] += project_count
                info["details"].append(
                    _("Stage project link (project_ids): %s project(s)") % project_count
                )

        for model_name, field_name, field_type in self._get_reference_fields():
            env_model = self.env[model_name]
            if field_name not in env_model._fields:
                continue
            domain = [(field_name, "in", [stage.id])]
            try:
                count = env_model.with_context(active_test=False).search_count(domain)
            except Exception:
                # Defensive fallback: skip unreadable model/field.
                continue
            if count <= 0:
                continue
            info["count"] += count
            info["details"].append(
                _("%s.%s: %s record(s)") % (model_name, field_name, count)
            )
            if model_name == "project.task" and field_name == "stage_id":
                info["task_count"] += count
        return info

    @api.model
    def _get_stages_reference_map(self, stages):
        result = {}
        for stage in stages:
            result[stage.id] = self._get_stage_reference_info(stage)
        return result

    @api.model
    def _is_stage_archivable(self, stage):
        return "active" in stage._fields

    def action_scan(self):
        self.ensure_one()
        stage_model = self.env["project.task.type"]
        if "active" in stage_model._fields:
            stages = stage_model.with_context(active_test=False).search([])
        else:
            stages = stage_model.search([])

        ref_map = self._get_stages_reference_map(stages)
        lines_commands = [(5, 0, 0)]
        for stage in stages:
            info = ref_map.get(stage.id, {"count": 0, "details": [], "project_count": 0, "task_count": 0})
            if info["count"] > 0:
                continue
            lines_commands.append(
                (
                    0,
                    0,
                    {
                        "stage_id": stage.id,
                        "stage_name": stage.display_name,
                        "project_count": info["project_count"],
                        "task_count": info["task_count"],
                        "reference_count": info["count"],
                        "reference_details": "\n".join(info["details"]) or _("No linked records found."),
                        "selected": True,
                    },
                )
            )
        self.write(
            {
                "line_ids": lines_commands,
                "scanned": True,
                "export_file": False,
                "export_filename": False,
            }
        )
        return self._action_open_wizard()

    def _action_open_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale Project Task Stage Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_cleanup_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("Please select at least one stage to clean."))

        log_model = self.env["ninassofts.stale.project.task.type.cleanup.log"]
        cleaned = 0
        skipped = 0
        for line in selected:
            stage = line.stage_id.exists()
            if not stage:
                log_model.create(
                    {
                        "stage_id": False,
                        "stage_name": line.stage_name or _("(missing stage)"),
                        "action": "skipped",
                        "details": _("Stage no longer exists."),
                        "reference_count": 0,
                        "project_count": line.project_count,
                    }
                )
                skipped += 1
                continue

            info = self._get_stage_reference_info(stage)
            if info["count"] > 0:
                log_model.create(
                    {
                        "stage_id": stage.id,
                        "stage_name": stage.display_name,
                        "action": "skipped",
                        "details": _("Server-side recheck blocked cleanup:\n%s") % "\n".join(info["details"]),
                        "reference_count": info["count"],
                        "project_count": info["project_count"],
                    }
                )
                skipped += 1
                continue

            if self._is_stage_archivable(stage):
                if stage.active:
                    stage.write({"active": False})
                    log_model.create(
                        {
                            "stage_id": stage.id,
                            "stage_name": stage.display_name,
                            "action": "archived",
                            "details": _("Stage archived (no linked records found)."),
                            "reference_count": 0,
                            "project_count": info["project_count"],
                        }
                    )
                    cleaned += 1
                else:
                    log_model.create(
                        {
                            "stage_id": stage.id,
                            "stage_name": stage.display_name,
                            "action": "skipped",
                            "details": _("Stage is already archived and has no linked records; no change applied."),
                            "reference_count": 0,
                            "project_count": info["project_count"],
                        }
                    )
                    skipped += 1
            else:
                stage_name = stage.display_name
                stage.unlink()
                log_model.create(
                    {
                        "stage_id": False,
                        "stage_name": stage_name,
                        "action": "unlinked",
                        "details": _("Stage deleted (no active field, no linked records found)."),
                        "reference_count": 0,
                        "project_count": info["project_count"],
                    }
                )
                cleaned += 1

        self.action_scan()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Stage Cleanup"),
                "message": _("%s stage(s) cleaned, %s skipped. See cleanup log for details.") % (cleaned, skipped),
                "type": "warning" if skipped else "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no candidate line to export. Run Scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "stage_id",
                "stage_name",
                "project_count",
                "task_count",
                "reference_count",
                "reference_details",
                "selected",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.stage_id.id or "",
                    line.stage_name or "",
                    line.project_count,
                    line.task_count,
                    line.reference_count,
                    line.reference_details or "",
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_project_task_type_candidates.csv"
        self.write({"export_file": content, "export_filename": filename})
        return self._action_open_wizard()

    @api.model
    def cron_scan_stale_task_types(self):
        """Safe cron: dry-run scan and log a summary only. No automatic cleanup."""
        stage_model = self.env["project.task.type"]
        if "active" in stage_model._fields:
            stages = stage_model.with_context(active_test=False).search([])
        else:
            stages = stage_model.search([])
        candidates = []
        for stage in stages:
            info = self._get_stage_reference_info(stage)
            if info["count"] == 0:
                candidates.append(stage.display_name)
        self.env["ninassofts.stale.project.task.type.cleanup.log"].create(
            {
                "stage_id": False,
                "stage_name": _("CRON SCAN"),
                "action": "skipped",
                "details": _(
                    "Dry-run scan completed. %s stage(s) scanned, %s candidate(s) with no linked records: %s"
                )
                % (
                    len(stages),
                    len(candidates),
                    ", ".join(candidates[:50]) + (_(" ...") if len(candidates) > 50 else ""),
                ),
                "reference_count": len(candidates),
                "project_count": 0,
            }
        )
        return True


class StaleProjectTaskTypeCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.project.task.type.cleanup.wizard.line"
    _description = "Stale Project Task Stage Cleanup Wizard Line"
    _order = "stage_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.project.task.type.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    stage_id = fields.Many2one(
        "project.task.type",
        string="Stage",
        required=True,
        ondelete="cascade",
    )
    stage_name = fields.Char(string="Stage Name", required=True)
    project_count = fields.Integer(string="Linked Projects", readonly=True)
    task_count = fields.Integer(string="Linked Tasks", readonly=True)
    reference_count = fields.Integer(string="Reference Count", readonly=True)
    reference_details = fields.Text(string="Reference Details", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
