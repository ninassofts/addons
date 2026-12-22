# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): validate project.task fields / wizard behavior on Odoo 20 runtime.
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleTaskCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.task.cleanup.wizard"
    _description = "Stale Task Cleanup Wizard"

    threshold_days = fields.Integer(string="Older Than (Days)", required=True, default=30)
    date_basis = fields.Selection(
        [
            ("date_last_stage_update", "Last Stage Update"),
            ("create_date", "Creation Date"),
            ("write_date", "Last Update"),
        ],
        string="Date Basis",
        required=True,
        default="date_last_stage_update",
    )
    project_id = fields.Many2one(
        "project.project",
        string="Project",
        help="Optional: limit preview to a single project.",
    )
    user_ids = fields.Many2many(
        "res.users",
        "ninassofts_stale_task_cleanup_wizard_user_rel",
        "wizard_id",
        "user_id",
        string="Assignees",
        help="Optional: limit to tasks assigned to any of these users.",
    )
    stage_id = fields.Many2one(
        "project.task.type",
        string="Stage",
        help="Optional: limit to a specific stage.",
    )
    include_folded = fields.Boolean(
        string="Include Folded/Done Stages",
        default=False,
        help="If disabled (recommended), tasks in folded stages are excluded from preview/archive.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.task.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(string="Preview Count", compute="_compute_preview_count")
    selected_count = fields.Integer(string="Selected Count", compute="_compute_preview_count")
    note = fields.Char(string="Note", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("Threshold must be at least 1 day."))

    def _get_filter_values(self):
        self.ensure_one()
        return {
            "threshold_days": self.threshold_days,
            "date_basis": self.date_basis,
            "project_id": self.project_id.id or False,
            "user_ids": self.user_ids.ids,
            "stage_id": self.stage_id.id or False,
            "include_folded": self.include_folded,
        }

    def _find_stale_tasks(self):
        self.ensure_one()
        log_model = self.env["ninassofts.stale.task.cleanup.log"]
        return log_model.find_stale_tasks(**self._get_filter_values())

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

    def action_preview(self):
        self.ensure_one()
        if self.threshold_days < 1:
            raise UserError(_("Threshold must be at least 1 day."))
        tasks = self._find_stale_tasks()
        log_model = self.env["ninassofts.stale.task.cleanup.log"]

        self.line_ids.unlink()
        lines = []
        for task in tasks:
            basis_dt = log_model._get_task_basis_date(task, self.date_basis)
            lines.append(fields.Command.create({
                "task_id": task.id,
                "project_id": task.project_id.id,
                "stage_id": task.stage_id.id,
                "assignee_names": ", ".join(task.user_ids.mapped("name")),
                "basis_date": basis_dt,
                "create_date_task": task.create_date,
                "selected": True,
            }))
        self.write({
            "line_ids": lines,
            "note": _("Preview generated: %s stale task(s) found.") % len(tasks),
        })

        self.env["ninassofts.stale.task.cleanup.log"].create({
            "mode": "dry_run",
            "threshold_days": self.threshold_days,
            "date_basis": self.date_basis,
            "project_id": self.project_id.id or False,
            "stage_id": self.stage_id.id or False,
            "include_folded": self.include_folded,
            "task_count": len(tasks),
            "task_ids": [fields.Command.set(tasks.ids)],
            "note": _("Dry-run preview. No task was archived."),
        })
        return self._reload_action()

    def action_archive_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one task to archive."))

        selected_tasks = selected_lines.mapped("task_id").exists()
        if not selected_tasks:
            raise UserError(_("No valid task selected."))

        # Server-side recheck: only archive tasks that still match stale criteria now.
        fresh_stale = self._find_stale_tasks()
        to_archive = selected_tasks & fresh_stale
        skipped = selected_tasks - to_archive

        if to_archive:
            # active=False archives the task (reversible in Odoo).
            to_archive.write({"active": False})

        self.env["ninassofts.stale.task.cleanup.log"].create({
            "mode": "archive",
            "threshold_days": self.threshold_days,
            "date_basis": self.date_basis,
            "project_id": self.project_id.id or False,
            "stage_id": self.stage_id.id or False,
            "include_folded": self.include_folded,
            "task_count": len(to_archive),
            "task_ids": [fields.Command.set(to_archive.ids)],
            "note": _(
                "Archived %s task(s). Skipped %s task(s) that no longer matched the stale criteria."
            ) % (len(to_archive), len(skipped)),
        })

        # Refresh preview to reflect current state.
        remaining = self._find_stale_tasks()
        log_model = self.env["ninassofts.stale.task.cleanup.log"]
        self.line_ids.unlink()
        lines = []
        for task in remaining:
            basis_dt = log_model._get_task_basis_date(task, self.date_basis)
            lines.append(fields.Command.create({
                "task_id": task.id,
                "project_id": task.project_id.id,
                "stage_id": task.stage_id.id,
                "assignee_names": ", ".join(task.user_ids.mapped("name")),
                "basis_date": basis_dt,
                "create_date_task": task.create_date,
                "selected": True,
            }))
        self.write({
            "line_ids": lines,
            "note": _(
                "Archive complete: %s archived, %s skipped, %s still matching."
            ) % (len(to_archive), len(skipped), len(remaining)),
        })
        return self._reload_action()

    def action_export_csv(self):
        self.ensure_one()
        lines = self.line_ids.filtered("selected") or self.line_ids
        if not lines:
            raise UserError(_("There is no preview line to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Task ID",
            "Task Name",
            "Project",
            "Stage",
            "Assignees",
            "Basis Date",
            "Create Date",
            "Selected",
        ])
        for line in lines:
            task = line.task_id
            writer.writerow([
                task.id or "",
                task.display_name or "",
                line.project_id.display_name or "",
                line.stage_id.display_name or "",
                line.assignee_names or "",
                fields.Datetime.to_string(line.basis_date) if line.basis_date else "",
                fields.Datetime.to_string(line.create_date_task) if line.create_date_task else "",
                "yes" if line.selected else "no",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_task_cleanup_preview_%s.csv" % fields.Datetime.now().strftime("%Y%m%d_%H%M%S")
        attachment = self.env["ir.attachment"].create({
            "name": filename,
            "type": "binary",
            "datas": content,
            "res_model": self._name,
            "res_id": self.id,
            "mimetype": "text/csv",
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


class StaleTaskCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.task.cleanup.wizard.line"
    _description = "Stale Task Cleanup Wizard Line"
    _order = "basis_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.task.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
    task_id = fields.Many2one(
        "project.task",
        string="Task",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    project_id = fields.Many2one(
        "project.project",
        string="Project",
        readonly=True,
        ondelete="set null",
    )
    stage_id = fields.Many2one(
        "project.task.type",
        string="Stage",
        readonly=True,
        ondelete="set null",
    )
    assignee_names = fields.Char(string="Assignees", readonly=True)
    basis_date = fields.Datetime(string="Basis Date", readonly=True)
    create_date_task = fields.Datetime(string="Task Created On", readonly=True)
