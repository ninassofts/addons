# -*- coding: utf-8 -*-
# Ported to Odoo 20.0 (best-effort). TODO 20.0: verify TransientModel/wizard APIs,
# ir.attachment download URL pattern, and project.task stage fields against Odoo 20 source.
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleProjectCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.project.cleanup.wizard"
    _description = "Stale Project Cleanup Wizard"

    threshold_days = fields.Integer(string="Older Than (Days)", required=True, default=180)
    date_basis = fields.Selection(
        [
            ("write_date", "Last Update"),
            ("create_date", "Creation Date"),
        ],
        string="Date Basis",
        required=True,
        default="write_date",
        help="Date used to evaluate staleness. 'Last Update' uses write_date with fallback to create_date.",
    )
    manager_id = fields.Many2one(
        "res.users",
        string="Project Manager",
        help="Optional: limit preview to projects managed by this user.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        help="Optional: limit preview to projects linked to this customer.",
    )
    exclude_with_open_tasks = fields.Boolean(
        string="Exclude Projects With Open Tasks",
        default=True,
        help="If enabled (recommended), projects that still have active tasks in non-folded stages are excluded.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.project.cleanup.wizard.line",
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
            "manager_id": self.manager_id.id or False,
            "partner_id": self.partner_id.id or False,
            "exclude_with_open_tasks": self.exclude_with_open_tasks,
        }

    def _find_stale_projects(self):
        self.ensure_one()
        log_model = self.env["ninassofts.stale.project.cleanup.log"]
        return log_model.find_stale_projects(**self._get_filter_values())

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

    def _prepare_lines(self, projects):
        self.ensure_one()
        log_model = self.env["ninassofts.stale.project.cleanup.log"]
        lines = []
        for project in projects:
            basis_dt = log_model._get_project_basis_date(project, self.date_basis)
            open_task_count = self.env["project.task"].search_count([
                ("project_id", "=", project.id),
                ("active", "=", True),
                "|",
                ("stage_id", "=", False),
                ("stage_id.fold", "=", False),
            ])
            lines.append(fields.Command.create({
                "project_id": project.id,
                "manager_id": project.user_id.id,
                "partner_id": project.partner_id.id,
                "basis_date": basis_dt,
                "create_date_project": project.create_date,
                "open_task_count": open_task_count,
                "selected": True,
            }))
        return lines

    def action_preview(self):
        self.ensure_one()
        if self.threshold_days < 1:
            raise UserError(_("Threshold must be at least 1 day."))
        projects = self._find_stale_projects()

        self.line_ids.unlink()
        lines = self._prepare_lines(projects)
        self.write({
            "line_ids": lines,
            "note": _("Preview generated: %s stale project(s) found.") % len(projects),
        })

        self.env["ninassofts.stale.project.cleanup.log"].create({
            "mode": "dry_run",
            "threshold_days": self.threshold_days,
            "date_basis": self.date_basis,
            "manager_id": self.manager_id.id or False,
            "partner_id": self.partner_id.id or False,
            "exclude_with_open_tasks": self.exclude_with_open_tasks,
            "project_count": len(projects),
            "project_ids": [fields.Command.set(projects.ids)],
            "note": _("Dry-run preview. No project was archived."),
        })
        return self._reload_action()

    def action_archive_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one project to archive."))

        selected_projects = selected_lines.mapped("project_id").exists()
        if not selected_projects:
            raise UserError(_("No valid project selected."))

        # Server-side recheck: only archive projects that still match stale criteria now.
        fresh_stale = self._find_stale_projects()
        to_archive = selected_projects & fresh_stale
        skipped = selected_projects - to_archive

        if to_archive:
            # active=False archives the project (reversible in Odoo).
            to_archive.write({"active": False})

        self.env["ninassofts.stale.project.cleanup.log"].create({
            "mode": "archive",
            "threshold_days": self.threshold_days,
            "date_basis": self.date_basis,
            "manager_id": self.manager_id.id or False,
            "partner_id": self.partner_id.id or False,
            "exclude_with_open_tasks": self.exclude_with_open_tasks,
            "project_count": len(to_archive),
            "project_ids": [fields.Command.set(to_archive.ids)],
            "note": _(
                "Archived %s project(s). Skipped %s project(s) that no longer matched the stale criteria."
            ) % (len(to_archive), len(skipped)),
        })

        # Refresh preview to reflect current state.
        remaining = self._find_stale_projects()
        self.line_ids.unlink()
        lines = self._prepare_lines(remaining)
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
            "Project ID",
            "Project Name",
            "Project Manager",
            "Customer",
            "Basis Date",
            "Create Date",
            "Open Tasks (non-folded)",
            "Selected",
        ])
        for line in lines:
            project = line.project_id
            writer.writerow([
                project.id or "",
                project.display_name or "",
                line.manager_id.display_name or "",
                line.partner_id.display_name or "",
                fields.Datetime.to_string(line.basis_date) if line.basis_date else "",
                fields.Datetime.to_string(line.create_date_project) if line.create_date_project else "",
                line.open_task_count,
                "yes" if line.selected else "no",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_project_cleanup_preview_%s.csv" % fields.Datetime.now().strftime("%Y%m%d_%H%M%S")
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
            # TODO 20.0: verify /web/content download URL is still the supported pattern.
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }


class StaleProjectCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.project.cleanup.wizard.line"
    _description = "Stale Project Cleanup Wizard Line"
    _order = "basis_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.project.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
    project_id = fields.Many2one(
        "project.project",
        string="Project",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    manager_id = fields.Many2one(
        "res.users",
        string="Project Manager",
        readonly=True,
        ondelete="set null",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        readonly=True,
        ondelete="set null",
    )
    basis_date = fields.Datetime(string="Basis Date", readonly=True)
    create_date_project = fields.Datetime(string="Project Created On", readonly=True)
    open_task_count = fields.Integer(string="Open Tasks", readonly=True)
