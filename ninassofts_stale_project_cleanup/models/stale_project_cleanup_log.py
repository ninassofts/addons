# -*- coding: utf-8 -*-
# Ported to Odoo 20.0 (best-effort). TODO 20.0: verify ORM APIs (fields.Command,
# _compute_display_name, project.task/stage fields) against Odoo 20 source.
from datetime import timedelta

from odoo import _, api, fields, models


class NinasSoftsStaleProjectCleanupLog(models.Model):
    _name = "ninassofts.stale.project.cleanup.log"
    _description = "Stale Project Cleanup Log"
    _order = "executed_at desc, id desc"

    name = fields.Char(string="Reference", required=True, default="New", copy=False)
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
        index=True,
    )
    mode = fields.Selection(
        [
            ("dry_run", "Dry Run"),
            ("archive", "Archive"),
            ("cron_archive", "Cron Archive"),
        ],
        string="Mode",
        required=True,
        default="dry_run",
        index=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", required=True, default=90)
    date_basis = fields.Selection(
        [
            ("write_date", "Last Update"),
            ("create_date", "Creation Date"),
        ],
        string="Date Basis",
        required=True,
        default="write_date",
    )
    manager_id = fields.Many2one(
        "res.users",
        string="Project Manager Filter",
        ondelete="set null",
        index=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer Filter",
        ondelete="set null",
        index=True,
    )
    exclude_with_open_tasks = fields.Boolean(
        string="Exclude Projects With Open Tasks",
        default=True,
    )
    project_count = fields.Integer(string="Project Count", default=0)
    project_ids = fields.Many2many(
        "project.project",
        "ninassofts_stale_project_cleanup_log_project_rel",
        "log_id",
        "project_id",
        string="Projects",
        context={"active_test": False},
    )
    note = fields.Text(string="Note")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        ondelete="restrict",
        index=True,
    )

    @api.depends("name", "executed_at", "mode")
    def _compute_display_name(self):
        mode_labels = dict(self._fields["mode"].selection)
        for rec in self:
            ts = fields.Datetime.to_string(rec.executed_at) if rec.executed_at else ""
            mode_label = mode_labels.get(rec.mode, rec.mode or "")
            rec.display_name = "[%s] %s %s" % (rec.name or _("New"), mode_label, ts)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = fields.Datetime.now().strftime("SPC-%Y%m%d-%H%M%S-%f")
        return super().create(vals_list)

    @api.model
    def _get_stale_project_domain(self, threshold_days, date_basis, manager_id=None, partner_id=None):
        """Build a conservative base domain for stale project candidates.

        Date filtering is applied in Python by ``_filter_stale_projects`` to support
        write_date fallback to create_date and avoid fragile ORM date expressions.
        """
        if int(threshold_days) < 1:
            raise ValueError(_("Threshold days must be at least 1."))
        if date_basis not in ("write_date", "create_date"):
            raise ValueError(_("Invalid date basis."))

        domain = [("active", "=", True)]
        if manager_id:
            domain.append(("user_id", "=", int(manager_id)))
        if partner_id:
            domain.append(("partner_id", "=", int(partner_id)))
        return domain

    @api.model
    def _get_project_basis_date(self, project, date_basis):
        """Return the datetime used to evaluate staleness for a project.

        For write_date basis, fallback to create_date when write_date is missing.
        """
        if date_basis == "write_date":
            return project.write_date or project.create_date
        return project.create_date

    @api.model
    def _project_has_open_tasks(self, project):
        """Return True if the project has active tasks not in a folded stage.

        Conservative definition: an active task is considered open when its stage
        is missing or not folded. Projects with such tasks are excluded by default.
        """
        task = self.env["project.task"].search(
            [
                ("project_id", "=", project.id),
                ("active", "=", True),
                "|",
                ("stage_id", "=", False),
                ("stage_id.fold", "=", False),
            ],
            limit=1,
        )
        return bool(task)

    @api.model
    def _filter_stale_projects(self, projects, threshold_days, date_basis, cutoff=None,
                               exclude_with_open_tasks=True):
        """Filter projects older than threshold. Conservative on missing dates."""
        cutoff_dt = cutoff or (fields.Datetime.now() - timedelta(days=int(threshold_days)))
        result = self.env["project.project"]
        for project in projects:
            basis_dt = self._get_project_basis_date(project, date_basis)
            if not basis_dt:
                # Missing dates are unusual; skip conservatively.
                continue
            if basis_dt > cutoff_dt:
                continue
            if exclude_with_open_tasks and self._project_has_open_tasks(project):
                continue
            result |= project
        return result

    @api.model
    def find_stale_projects(self, threshold_days, date_basis, manager_id=None,
                            partner_id=None, exclude_with_open_tasks=True):
        """Return stale project.project recordset matching filters (server-side)."""
        domain = self._get_stale_project_domain(
            threshold_days=threshold_days,
            date_basis=date_basis,
            manager_id=manager_id,
            partner_id=partner_id,
        )
        candidates = self.env["project.project"].search(domain)
        return self._filter_stale_projects(
            candidates,
            threshold_days=threshold_days,
            date_basis=date_basis,
            exclude_with_open_tasks=exclude_with_open_tasks,
        )

    @api.model
    def cron_archive_stale_projects(self, threshold_days=180, date_basis="write_date",
                                    exclude_with_open_tasks=True):
        """Cron entry point (disabled by default).

        Conservative defaults: 180 days, last update (write_date), exclude projects
        with open tasks. Rechecks domain server-side and logs archived projects.
        """
        projects = self.find_stale_projects(
            threshold_days=threshold_days,
            date_basis=date_basis,
            exclude_with_open_tasks=exclude_with_open_tasks,
        )
        if not projects:
            self.create({
                "mode": "cron_archive",
                "threshold_days": int(threshold_days),
                "date_basis": date_basis,
                "exclude_with_open_tasks": bool(exclude_with_open_tasks),
                "project_count": 0,
                "note": _("Cron executed: no stale projects found."),
            })
            return True

        # Server-side recheck right before write.
        rechecked = self.find_stale_projects(
            threshold_days=threshold_days,
            date_basis=date_basis,
            exclude_with_open_tasks=exclude_with_open_tasks,
        )
        to_archive = projects & rechecked
        if to_archive:
            to_archive.write({"active": False})
        self.create({
            "mode": "cron_archive",
            "threshold_days": int(threshold_days),
            "date_basis": date_basis,
            "exclude_with_open_tasks": bool(exclude_with_open_tasks),
            "project_count": len(to_archive),
            "project_ids": [fields.Command.set(to_archive.ids)],
            "note": _("Cron archived %s stale project(s).") % len(to_archive),
        })
        return True
