import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StaleCrmStageCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.crm.stage.cleanup.wizard"
    _description = "Stale CRM Stage Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.crm.stage.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scan_done = fields.Boolean(string="Scan Done", default=False)
    scan_summary = fields.Text(string="Scan Summary", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    def _action_open_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale CRM Stage Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }

    def _get_stage_reference_fields(self):
        """Return list of (model_name, field_name, field_type) referencing crm.stage.

        Defensive scan of the registry. Includes explicit crm.lead.stage_id when present.
        """
        refs = []
        for model_name, model in self.env.registry.models.items():
            if model_name.startswith("ninassofts.stale.crm.stage.cleanup.wizard"):
                continue
            if not getattr(model, "_auto", False):
                continue
            # Skip transient models to avoid noise and non-persistent references.
            if getattr(model, "_transient", False):
                continue
            for field_name, field in model._fields.items():
                if field_name in ("id", "__last_update"):
                    continue
                comodel = getattr(field, "comodel_name", None)
                if comodel != "crm.stage":
                    continue
                field_type = getattr(field, "type", None)
                if field_type in ("many2one", "many2many"):
                    refs.append((model_name, field_name, field_type))

        # Explicit defensive inclusion of crm.lead.stage_id.
        if "crm.lead" in self.env.registry.models:
            lead_model = self.env.registry["crm.lead"]
            lead_field = lead_model._fields.get("stage_id")
            if lead_field and getattr(lead_field, "comodel_name", None) == "crm.stage":
                key = ("crm.lead", "stage_id", "many2one")
                if key not in refs:
                    refs.append(key)
        return refs

    def _count_stage_references(self, stage_id, ref_fields):
        """Count linked records for a stage across discovered reference fields.

        Uses sudo() only to avoid false negatives caused by access rules, which could
        otherwise lead to unsafe cleanup decisions. Only counts and model/field names
        are returned; no record data is exposed.
        """
        count = 0
        details = []
        for model_name, field_name, field_type in ref_fields:
            model = self.env.get(model_name)
            if model is None:
                continue
            if field_name not in model._fields:
                continue
            try:
                if field_type == "many2one":
                    rec_count = model.sudo().search_count([(field_name, "=", stage_id)])
                else:
                    rec_count = model.sudo().search_count([(field_name, "in", stage_id)])
            except Exception as exc:
                _logger.warning(
                    "Stale CRM stage cleanup: skipped reference %s.%s (%s): %s",
                    model_name,
                    field_name,
                    field_type,
                    exc,
                )
                continue
            if rec_count:
                count += rec_count
                details.append(f"{model_name}.{field_name}={rec_count}")
        return count, ", ".join(details)

    def action_scan(self):
        self.ensure_one()
        self.line_ids.unlink()
        ref_fields = self._get_stage_reference_fields()
        stage_model = self.env["crm.stage"].with_context(active_test=False)
        stages = stage_model.search([])

        lines = []
        for stage in stages:
            linked_count, details = self._count_stage_references(stage.id, ref_fields)
            if linked_count != 0:
                continue
            has_active = "active" in stage._fields
            recommended = "archive" if has_active else "delete"
            line_vals = {
                "stage_id": stage.id,
                "stage_id_snapshot": stage.id,
                "stage_name": stage.display_name or getattr(stage, "name", False) or str(stage.id),
                "linked_count": linked_count,
                "linked_models": details or "",
                "recommended_action": recommended,
                "selected": True,
                "is_active": bool(stage.active) if has_active else True,
                "fold": bool(stage.fold) if "fold" in stage._fields else False,
                "sequence": stage.sequence if "sequence" in stage._fields else 0,
            }
            if "team_id" in stage._fields and stage.team_id:
                line_vals["team_id"] = stage.team_id.id
            lines.append((0, 0, line_vals))

        summary = _(
            "Dry-run completed. Scanned %s CRM stage(s). %s unused stage(s) found. "
            "Reference fields checked: %s."
        ) % (len(stages), len(lines), len(ref_fields))
        self.write(
            {
                "line_ids": lines,
                "scan_done": True,
                "scan_summary": summary,
                "export_file": False,
                "export_filename": False,
            }
        )
        return self._action_open_wizard()

    def action_cleanup_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("No stage selected for cleanup."))

        ref_fields = self._get_stage_reference_fields()
        log_model = self.env["ninassofts.stale.crm.stage.cleanup.log"]

        selected_data = []
        for line in selected:
            selected_data.append(
                {
                    "stage_id": line.stage_id.id if line.stage_id else False,
                    "stage_id_snapshot": line.stage_id_snapshot or (line.stage_id.id if line.stage_id else 0),
                    "stage_name": line.stage_name or _("(unknown stage)"),
                }
            )

        cleaned = 0
        skipped = 0
        for data in selected_data:
            stage = False
            if data["stage_id"]:
                stage = self.env["crm.stage"].with_context(active_test=False).browse(data["stage_id"]).exists()
            if not stage:
                log_model.create(
                    {
                        "stage_name": data["stage_name"],
                        "stage_id_snapshot": data["stage_id_snapshot"],
                        "action": "skipped",
                        "details": _("Stage no longer exists."),
                        "user_id": self.env.user.id,
                    }
                )
                skipped += 1
                continue

            # Server-side recheck before any destructive action.
            linked_count, details = self._count_stage_references(stage.id, ref_fields)
            if linked_count > 0:
                log_model.create(
                    {
                        "stage_name": stage.display_name or data["stage_name"],
                        "stage_id_snapshot": stage.id,
                        "action": "skipped",
                        "details": _("Skipped: linked records found during recheck (%s).") % details,
                        "user_id": self.env.user.id,
                    }
                )
                skipped += 1
                continue

            if "active" in stage._fields:
                # Prefer archive when the active field exists.
                if not stage.active:
                    log_model.create(
                        {
                            "stage_name": stage.display_name or data["stage_name"],
                            "stage_id_snapshot": stage.id,
                            "action": "skipped",
                            "details": _("Skipped: stage is already archived and has no linked records."),
                            "user_id": self.env.user.id,
                        }
                    )
                    skipped += 1
                    continue
                stage.write({"active": False})
                log_model.create(
                    {
                        "stage_name": stage.display_name or data["stage_name"],
                        "stage_id_snapshot": stage.id,
                        "action": "archived",
                        "details": _("Archived because no linked records were found."),
                        "user_id": self.env.user.id,
                    }
                )
                cleaned += 1
            else:
                stage_name = stage.display_name or data["stage_name"]
                stage_id = stage.id
                # Final server-side recheck before unlink.
                linked_count2, details2 = self._count_stage_references(stage_id, ref_fields)
                if linked_count2 > 0:
                    log_model.create(
                        {
                            "stage_name": stage_name,
                            "stage_id_snapshot": stage_id,
                            "action": "skipped",
                            "details": _("Skipped: linked records found during final recheck (%s).") % details2,
                            "user_id": self.env.user.id,
                        }
                    )
                    skipped += 1
                    continue
                stage.unlink()
                log_model.create(
                    {
                        "stage_name": stage_name,
                        "stage_id_snapshot": stage_id,
                        "action": "deleted",
                        "details": _("Deleted because no active field exists and no linked records were found."),
                        "user_id": self.env.user.id,
                    }
                )
                cleaned += 1

        # Refresh preview after cleanup.
        self.action_scan()
        cleanup_summary = _("Cleanup finished. Cleaned: %s. Skipped: %s.") % (cleaned, skipped)
        self.scan_summary = "%s\n%s" % (cleanup_summary, self.scan_summary or "")
        return self._action_open_wizard()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run a dry-run first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Stage ID",
                "Stage Name",
                "Team",
                "Active",
                "Fold",
                "Sequence",
                "Linked Count",
                "Linked Models",
                "Recommended Action",
                "Selected",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.stage_id_snapshot or (line.stage_id.id if line.stage_id else ""),
                    line.stage_name or "",
                    line.team_id.display_name if line.team_id else "",
                    "yes" if line.is_active else "no",
                    "yes" if line.fold else "no",
                    line.sequence,
                    line.linked_count,
                    line.linked_models or "",
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                ]
            )

        data = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_crm_stages_preview.csv"
        self.write({"export_file": data, "export_filename": filename})
        return self._action_open_wizard()

    @api.model
    def _cron_cleanup_stale_stages(self):
        """Cron entry point (disabled by default). Scans and archives/deletes unused stages.

        The cron is safe by default: it only acts on stages with no linked records after
        server-side recheck.
        """
        wizard = self.create({})
        wizard.action_scan()
        # Select all preview lines (unused only) and cleanup.
        wizard.line_ids.write({"selected": True})
        if wizard.line_ids:
            wizard.action_cleanup_selected()
        _logger.info("Stale CRM stage cleanup cron executed. Summary: %s", wizard.scan_summary)
        return True


class StaleCrmStageCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.crm.stage.cleanup.wizard.line"
    _description = "Stale CRM Stage Cleanup Wizard Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.crm.stage.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    stage_id = fields.Many2one(
        "crm.stage",
        string="Stage",
        required=False,
        ondelete="set null",
        readonly=True,
    )
    stage_id_snapshot = fields.Integer(string="Stage ID", readonly=True)
    stage_name = fields.Char(string="Stage Name", readonly=True)
    team_id = fields.Many2one(
        "crm.team",
        string="Sales Team",
        readonly=True,
        ondelete="set null",
    )
    is_active = fields.Boolean(string="Active", readonly=True, default=True)
    fold = fields.Boolean(string="Folded", readonly=True)
    sequence = fields.Integer(string="Sequence", readonly=True, default=10)
    linked_count = fields.Integer(string="Linked Records", readonly=True)
    linked_models = fields.Char(string="Linked Models", readonly=True)
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("delete", "Delete"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select", default=True)
