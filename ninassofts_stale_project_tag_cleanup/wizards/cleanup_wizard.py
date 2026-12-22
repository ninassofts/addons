import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NinasSoftsStaleProjectTagCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.project.tag.cleanup.wizard"
    _description = "Stale Project Tag Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.project.tag.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    summary_message = fields.Text(string="Last Result", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    def _get_tag_usage(self, tag):
        """Return (task_count, project_count) for a project.tags record.

        The lookup is defensive: it only queries models/fields that exist in the
        current database schema.
        """
        self.ensure_one()
        task_count = 0
        project_count = 0
        if "project.task" in self.env:
            task_model = self.env["project.task"]
            if "tag_ids" in task_model._fields:
                task_count = task_model.search_count([("tag_ids", "in", tag.id)])
        if "project.project" in self.env:
            project_model = self.env["project.project"]
            if "tag_ids" in project_model._fields:
                project_count = project_model.search_count([("tag_ids", "in", tag.id)])
        return task_count, project_count

    def _get_project_tags(self):
        """Return project.tags recordset, including archived tags when supported."""
        self.ensure_one()
        if "project.tags" not in self.env:
            raise UserError(_("The Project Tags model (project.tags) is not available."))
        tag_model = self.env["project.tags"]
        if "active" in tag_model._fields:
            return tag_model.with_context(active_test=False).search([])
        return tag_model.search([])

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale Project Tag Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_scan(self):
        self.ensure_one()
        self.line_ids.unlink()
        lines = []
        tags = self._get_project_tags()
        for tag in tags:
            task_count, project_count = self._get_tag_usage(tag)
            if task_count == 0 and project_count == 0:
                lines.append(
                    (
                        0,
                        0,
                        {
                            "tag_id": tag.id,
                            "tag_name": tag.display_name,
                            "tag_color": tag.color if "color" in tag._fields else 0,
                            "task_count": task_count,
                            "project_count": project_count,
                            "selected": True,
                            "tag_active": tag.active if "active" in tag._fields else True,
                        },
                    )
                )
        self.write(
            {
                "line_ids": lines,
                "scanned": True,
                "export_file": False,
                "export_filename": False,
                "summary_message": _("Scan completed: %s unused tag(s) found.") % len(lines),
            }
        )
        return self._action_reload()

    def _do_cleanup(self):
        """Clean selected tags with server-side rechecks.

        Returns a dict with counters and a human-readable summary.
        """
        self.ensure_one()
        log_model = self.env["ninassofts.stale.project.tag.cleanup.log"]
        selected_lines = self.line_ids.filtered(lambda line: line.selected and line.tag_id)
        cleaned = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            tag = line.tag_id.exists()
            if not tag:
                log_model.create(
                    {
                        "tag_name": line.tag_name or _("Unknown"),
                        "tag_id_original": line.tag_id.id or 0,
                        "action_taken": "skipped",
                        "details": _("Tag no longer exists."),
                    }
                )
                skipped += 1
                continue

            task_count, project_count = self._get_tag_usage(tag)
            if task_count > 0 or project_count > 0:
                log_model.create(
                    {
                        "tag_name": tag.display_name,
                        "tag_id_original": tag.id,
                        "action_taken": "skipped",
                        "details": _(
                            "Skipped: tag is now linked (%(tasks)s task(s), %(projects)s project(s))."
                        )
                        % {"tasks": task_count, "projects": project_count},
                    }
                )
                skipped += 1
                continue

            try:
                if "active" in tag._fields:
                    if tag.active:
                        tag_name = tag.display_name
                        tag_id_original = tag.id
                        tag.write({"active": False})
                        log_model.create(
                            {
                                "tag_name": tag_name,
                                "tag_id_original": tag_id_original,
                                "action_taken": "archived",
                                "details": _("Tag archived because it had no linked tasks or projects."),
                            }
                        )
                        cleaned += 1
                    else:
                        log_model.create(
                            {
                                "tag_name": tag.display_name,
                                "tag_id_original": tag.id,
                                "action_taken": "skipped",
                                "details": _("Tag is already archived and unused; no action taken."),
                            }
                        )
                        skipped += 1
                else:
                    tag_name = tag.display_name
                    tag_id_original = tag.id
                    tag.unlink()
                    log_model.create(
                        {
                            "tag_name": tag_name,
                            "tag_id_original": tag_id_original,
                            "action_taken": "unlinked",
                            "details": _(
                                "Tag deleted because it had no linked tasks or projects and no active field exists."
                            ),
                        }
                    )
                    cleaned += 1
            except Exception as exc:
                log_model.create(
                    {
                        "tag_name": tag.display_name if tag.exists() else (line.tag_name or _("Unknown")),
                        "tag_id_original": tag.id if tag.exists() else (line.tag_id.id or 0),
                        "action_taken": "error",
                        "details": _("Error while cleaning tag: %s") % str(exc),
                    }
                )
                errors += 1

        summary = _("Cleanup finished: %(cleaned)s cleaned, %(skipped)s skipped, %(errors)s errors.") % {
            "cleaned": cleaned,
            "skipped": skipped,
            "errors": errors,
        }
        return {
            "cleaned": cleaned,
            "skipped": skipped,
            "errors": errors,
            "summary": summary,
        }

    def action_cleanup_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda line: line.selected and line.tag_id)
        if not selected_lines:
            raise UserError(_("No selected tag to clean. Run Scan and select at least one line."))
        result = self._do_cleanup()
        # Refresh preview after cleanup to reflect current state.
        self.action_scan()
        self.write({"summary_message": result["summary"]})
        return self._action_reload()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run Scan first."))
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Tag ID",
                "Tag Name",
                "Color",
                "Active",
                "Task Count",
                "Project Count",
                "Recommended Action",
                "Selected",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.tag_id.id if line.tag_id else "",
                    line.tag_name or "",
                    line.tag_color,
                    "yes" if line.tag_active else "no",
                    line.task_count,
                    line.project_count,
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                ]
            )
        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_project_tags_preview.csv"
        self.write({"export_file": content, "export_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=export_file&filename_field=export_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }


class NinasSoftsStaleProjectTagCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.project.tag.cleanup.wizard.line"
    _description = "Stale Project Tag Cleanup Wizard Line"
    _order = "tag_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.project.tag.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    tag_id = fields.Many2one(
        "project.tags",
        string="Tag",
        readonly=True,
        ondelete="set null",
    )
    tag_name = fields.Char(string="Tag Name", readonly=True)
    tag_color = fields.Integer(string="Color", readonly=True)
    task_count = fields.Integer(string="Task Count", readonly=True)
    project_count = fields.Integer(string="Project Count", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
    tag_active = fields.Boolean(string="Active", readonly=True)
    recommended_action = fields.Char(
        string="Recommended Action",
        compute="_compute_recommended_action",
    )

    @api.depends("tag_active", "tag_id")
    def _compute_recommended_action(self):
        for line in self:
            tag = line.tag_id
            if tag and "active" in tag._fields:
                if line.tag_active:
                    line.recommended_action = _("Archive")
                else:
                    line.recommended_action = _("Already archived (unused)")
            elif tag:
                line.recommended_action = _("Delete")
            else:
                line.recommended_action = _("Skipped (missing tag)")
