# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): validate project.task fields (date_last_stage_update, active, user_ids,
# stage_id.fold) and translation API (_ vs self.env._) against Odoo 20 source/runtime.
from datetime import timedelta

from odoo import _, api, fields, models


class NinasSoftsStaleTaskCleanupLog(models.Model):
    _name = "ninassofts.stale.task.cleanup.log"
    _description = "Stale Task Cleanup Log"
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
    threshold_days = fields.Integer(string="Threshold (Days)", required=True, default=30)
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
        string="Project Filter",
        ondelete="set null",
        index=True,
    )
    stage_id = fields.Many2one(
        "project.task.type",
        string="Stage Filter",
        ondelete="set null",
    )
    include_folded = fields.Boolean(string="Include Folded Stages", default=False)
    task_count = fields.Integer(string="Task Count", default=0)
    task_ids = fields.Many2many(
        "project.task",
        "ninassofts_stale_task_cleanup_log_task_rel",
        "log_id",
        "task_id",
        string="Tasks",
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
                vals["name"] = fields.Datetime.now().strftime("STC-%Y%m%d-%H%M%S-%f")
        return super().create(vals_list)

    @api.model
    def _get_stale_task_domain(self, threshold_days, date_basis, project_id=None,
                               user_ids=None, stage_id=None, include_folded=False):
        """Build a conservative base domain for stale task candidates.

        Date filtering is applied in Python by ``_filter_stale_tasks`` to support
        date_last_stage_update fallback and avoid fragile ORM date expressions.
        """
        if int(threshold_days) < 1:
            raise ValueError(_("Threshold days must be at least 1."))
        if date_basis not in ("date_last_stage_update", "create_date", "write_date"):
            raise ValueError(_("Invalid date basis."))

        domain = [("active", "=", True)]
        if not include_folded:
            # Conservative: exclude folded stages; keep tasks with no stage.
            domain += ["|", ("stage_id", "=", False), ("stage_id.fold", "=", False)]
        if project_id:
            domain.append(("project_id", "=", int(project_id)))
        if stage_id:
            domain.append(("stage_id", "=", int(stage_id)))
        if user_ids:
            domain.append(("user_ids", "in", list(user_ids)))
        return domain

    @api.model
    def _get_task_basis_date(self, task, date_basis):
        """Return the datetime used to evaluate staleness for a task."""
        if date_basis == "date_last_stage_update":
            return task.date_last_stage_update or task.create_date
        if date_basis == "write_date":
            return task.write_date or task.create_date
        return task.create_date

    @api.model
    def _filter_stale_tasks(self, tasks, threshold_days, date_basis, cutoff=None):
        """Filter tasks older than threshold. Conservative on missing dates."""
        cutoff_dt = cutoff or (fields.Datetime.now() - timedelta(days=int(threshold_days)))
        result = self.env["project.task"]
        for task in tasks:
            basis_dt = self._get_task_basis_date(task, date_basis)
            if not basis_dt:
                # Missing dates are unusual; skip conservatively.
                continue
            if basis_dt <= cutoff_dt:
                result |= task
        return result

    @api.model
    def find_stale_tasks(self, threshold_days, date_basis, project_id=None,
                         user_ids=None, stage_id=None, include_folded=False):
        """Return stale project.task recordset matching filters (server-side)."""
        domain = self._get_stale_task_domain(
            threshold_days=threshold_days,
            date_basis=date_basis,
            project_id=project_id,
            user_ids=user_ids,
            stage_id=stage_id,
            include_folded=include_folded,
        )
        candidates = self.env["project.task"].search(domain)
        return self._filter_stale_tasks(candidates, threshold_days, date_basis)

    @api.model
    def cron_archive_stale_tasks(self, threshold_days=90, date_basis="date_last_stage_update",
                                 include_folded=False):
        """Cron entry point (disabled by default).

        Conservative defaults: 90 days, last stage update, folded stages excluded.
        Rechecks domain server-side and logs the archived tasks.
        """
        tasks = self.find_stale_tasks(
            threshold_days=threshold_days,
            date_basis=date_basis,
            include_folded=include_folded,
        )
        if not tasks:
            self.create({
                "mode": "cron_archive",
                "threshold_days": int(threshold_days),
                "date_basis": date_basis,
                "include_folded": bool(include_folded),
                "task_count": 0,
                "note": _("Cron executed: no stale tasks found."),
            })
            return True

        # Server-side recheck right before write.
        rechecked = self.find_stale_tasks(
            threshold_days=threshold_days,
            date_basis=date_basis,
            include_folded=include_folded,
        )
        to_archive = tasks & rechecked
        if to_archive:
            to_archive.write({"active": False})
        self.create({
            "mode": "cron_archive",
            "threshold_days": int(threshold_days),
            "date_basis": date_basis,
            "include_folded": bool(include_folded),
            "task_count": len(to_archive),
            "task_ids": [fields.Command.set(to_archive.ids)],
            "note": _("Cron archived %s stale task(s).") % len(to_archive),
        })
        return True
