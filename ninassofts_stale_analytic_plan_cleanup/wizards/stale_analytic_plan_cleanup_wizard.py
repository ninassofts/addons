# -*- coding: utf-8 -*-
import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)


class StaleAnalyticPlanCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.analytic.plan.cleanup.wizard"
    _description = "Stale Analytic Plan Cleanup Wizard"

    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.analytic.plan.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Scan Results",
    )
    scanned_count = fields.Integer(string="Plans Scanned", readonly=True)
    stale_count = fields.Integer(string="Stale Plans Found", readonly=True)
    scan_date = fields.Datetime(string="Scan Date", readonly=True)
    notes = fields.Text(string="Notes", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # Auto-scan on open for admin convenience.
        scan_vals = self._build_scan_vals()
        for key in ("line_ids", "scanned_count", "stale_count", "scan_date", "notes"):
            if key in fields_list or not fields_list:
                res[key] = scan_vals[key]
        return res

    def _ensure_admin(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only system administrators can run stale analytic plan cleanup."))

    def _build_scan_vals(self):
        self._ensure_admin()
        plan_model = self.env["account.analytic.plan"]
        plans = plan_model.search([], order="id asc")
        refs_map = self._collect_plan_references(plans)
        lines = []
        stale_count = 0
        for plan in plans:
            refs = refs_map.get(plan.id, [])
            ref_count = sum(count for _model, _field, count in refs)
            summary = self._format_reference_summary(refs)
            is_stale = ref_count == 0
            can_archive = is_stale and self._plan_supports_active(plan)
            can_delete = is_stale
            if is_stale:
                stale_count += 1
            lines.append(fields.Command.create({
                "plan_id": plan.id,
                "plan_name": plan.display_name or plan.name or str(plan.id),
                "reference_count": ref_count,
                "reference_summary": summary or _("No references found."),
                "is_stale": is_stale,
                "can_archive": can_archive,
                "can_delete": can_delete,
                "selected": is_stale,
                "proposed_action": "archive" if can_archive else ("delete" if can_delete else "skip"),
            }))
        notes = _(
            "Scan completed. %s plan(s) scanned, %s stale candidate(s) found. "
            "A plan is considered stale only when no Many2one reference to it is found across non-transient models."
        ) % (len(plans), stale_count)
        return {
            "line_ids": lines,
            "scanned_count": len(plans),
            "stale_count": stale_count,
            "scan_date": fields.Datetime.now(),
            "notes": notes,
        }

    def _plan_supports_active(self, plan):
        return "active" in plan._fields

    def _collect_plan_references(self, plans):
        """Return {plan_id: [(model_name, field_name, count), ...]}.

        Defensive scan: checks every stored Many2one field in non-transient models
        whose comodel is account.analytic.plan. This includes account.analytic.account.plan_id
        and any custom/module references.
        """
        refs = {plan.id: [] for plan in plans}
        if not plans:
            return refs

        plan_ids = plans.ids
        for model_name, model_cls in self.env.registry.items():
            if model_name not in self.env:
                continue
            if getattr(model_cls, "_transient", False):
                continue
            if getattr(model_cls, "_abstract", False):
                continue
            try:
                model = self.env[model_name]
            except Exception:
                continue
            if not hasattr(model, "_fields"):
                continue
            for field_name, field in model._fields.items():
                if getattr(field, "type", None) != "many2one":
                    continue
                if getattr(field, "comodel_name", None) != "account.analytic.plan":
                    continue
                if not getattr(field, "store", False):
                    continue
                # Use sudo() only to read existence metadata for counting references;
                # this is an admin-only cleanup tool and we do not expose record content.
                try:
                    target = model.sudo()
                    # Guard against models without a DB table.
                    if not target._auto:
                        continue
                    target.check_access_rights("read", raise_exception=False)
                    grouped = target._read_group(
                        domain=[(field_name, "in", plan_ids)],
                        groupby=[field_name],
                        aggregates=["__count"],
                    )
                    for plan_rec, count in grouped:
                        if plan_rec and plan_rec.id in refs and count:
                            refs[plan_rec.id].append((model_name, field_name, count))
                except Exception as exc:
                    _logger.debug(
                        "Skipping reference scan for %s.%s: %s",
                        model_name,
                        field_name,
                        exc,
                    )
                    continue
        return refs

    def _format_reference_summary(self, refs):
        if not refs:
            return ""
        parts = []
        for model_name, field_name, count in sorted(refs, key=lambda item: (item[0], item[1])):
            parts.append(_("%s.%s: %s") % (model_name, field_name, count))
        return "\n".join(parts)

    def action_scan(self):
        self.ensure_one()
        self._ensure_admin()
        vals = self._build_scan_vals()
        # Replace lines safely.
        self.write({
            "line_ids": [fields.Command.clear()] + vals["line_ids"],
            "scanned_count": vals["scanned_count"],
            "stale_count": vals["stale_count"],
            "scan_date": vals["scan_date"],
            "notes": vals["notes"],
            "export_file": False,
            "export_filename": False,
        })
        return self._return_action()

    def action_cleanup_selected(self):
        self.ensure_one()
        self._ensure_admin()
        selected_lines = self.line_ids.filtered(lambda line: line.selected)
        if not selected_lines:
            raise UserError(_("Please select at least one stale plan to clean up."))

        log_model = self.env["ninassofts.stale.analytic.plan.cleanup.log"]
        cleaned = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            plan = line.plan_id.exists()
            if not plan:
                log_model.create({
                    "plan_name": line.plan_name or _("(missing plan)"),
                    "plan_id_snapshot": 0,
                    "action": "skipped",
                    "reference_count": line.reference_count,
                    "reference_summary": line.reference_summary,
                    "details": _("Plan no longer exists; nothing to do."),
                })
                skipped += 1
                continue

            # Server-side recheck right before action.
            refs_map = self._collect_plan_references(plan)
            refs = refs_map.get(plan.id, [])
            ref_count = sum(count for _model, _field, count in refs)
            summary = self._format_reference_summary(refs)

            line.write({
                "reference_count": ref_count,
                "reference_summary": summary or _("No references found."),
                "is_stale": ref_count == 0,
                "can_archive": ref_count == 0 and self._plan_supports_active(plan),
                "can_delete": ref_count == 0,
                "proposed_action": "archive" if (ref_count == 0 and self._plan_supports_active(plan)) else ("delete" if ref_count == 0 else "skip"),
            })

            if ref_count > 0:
                log_model.create({
                    "plan_name": plan.display_name or plan.name,
                    "plan_id_snapshot": plan.id,
                    "action": "skipped",
                    "reference_count": ref_count,
                    "reference_summary": summary,
                    "details": _("Skipped because references were detected during server-side recheck."),
                })
                skipped += 1
                continue

            plan_name = plan.display_name or plan.name or str(plan.id)
            plan_id_snapshot = plan.id
            try:
                if self._plan_supports_active(plan):
                    plan.write({"active": False})
                    action = "archived"
                    details = _("Plan archived after server-side recheck confirmed no references.")
                else:
                    # Recheck once more defensively before unlink.
                    refs_map2 = self._collect_plan_references(plan)
                    refs2 = refs_map2.get(plan.id, [])
                    ref_count2 = sum(count for _model, _field, count in refs2)
                    if ref_count2 > 0:
                        summary2 = self._format_reference_summary(refs2)
                        log_model.create({
                            "plan_name": plan_name,
                            "plan_id_snapshot": plan_id_snapshot,
                            "action": "skipped",
                            "reference_count": ref_count2,
                            "reference_summary": summary2,
                            "details": _("Skipped before deletion because references were detected during final recheck."),
                        })
                        skipped += 1
                        continue
                    plan.unlink()
                    action = "deleted"
                    details = _("Plan deleted after server-side recheck confirmed no references and no active field exists.")
                log_model.create({
                    "plan_name": plan_name,
                    "plan_id_snapshot": plan_id_snapshot,
                    "action": action,
                    "reference_count": 0,
                    "reference_summary": _("No references found."),
                    "details": details,
                })
                cleaned += 1
            except Exception as exc:
                _logger.exception("Failed to clean stale analytic plan %s (%s)", plan_id_snapshot, plan_name)
                log_model.create({
                    "plan_name": plan_name,
                    "plan_id_snapshot": plan_id_snapshot,
                    "action": "error",
                    "reference_count": 0,
                    "reference_summary": _("No references found at recheck time."),
                    "details": _("Cleanup failed: %s") % str(exc),
                })
                errors += 1

        # Refresh scan after cleanup.
        vals = self._build_scan_vals()
        self.write({
            "line_ids": [fields.Command.clear()] + vals["line_ids"],
            "scanned_count": vals["scanned_count"],
            "stale_count": vals["stale_count"],
            "scan_date": vals["scan_date"],
            "notes": _(
                "Cleanup finished. Cleaned: %s, Skipped: %s, Errors: %s. %s"
            ) % (cleaned, skipped, errors, vals["notes"]),
            "export_file": False,
            "export_filename": False,
        })
        return self._return_action()

    def action_export_csv(self):
        self.ensure_one()
        self._ensure_admin()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Plan ID",
            "Plan Name",
            "Stale",
            "Reference Count",
            "Proposed Action",
            "Selected",
            "Reference Summary",
        ])
        for line in self.line_ids:
            writer.writerow([
                line.plan_id.id if line.plan_id else "",
                line.plan_name or "",
                "yes" if line.is_stale else "no",
                line.reference_count,
                line.proposed_action or "",
                "yes" if line.selected else "no",
                (line.reference_summary or "").replace("\n", " | "),
            ])
        content = output.getvalue().encode("utf-8")
        filename = "stale_analytic_plans_%s.csv" % fields.Datetime.now().strftime("%Y%m%d_%H%M%S")
        self.write({
            "export_file": base64.b64encode(content),
            "export_filename": filename,
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=export_file&filename_field=export_filename&download=true" % (
                self._name,
                self.id,
            ),
            "target": "self",
        }

    def _return_action(self):
        view = self.env.ref(
            "ninassofts_stale_analytic_plan_cleanup.view_stale_analytic_plan_cleanup_wizard_form",
            raise_if_not_found=False,
        )
        action = {
            "type": "ir.actions.act_window",
            "name": _("Stale Analytic Plan Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }
        if view:
            action["view_id"] = view.id
        return action

    @api.model
    def _cron_cleanup(self):
        """Safe automatic cleanup: only plans with zero references at recheck time.
        Disabled by default via cron active=False.
        """
        _logger.info("Starting stale analytic plan cleanup cron (safe mode).")
        plan_model = self.env["account.analytic.plan"]
        plans = plan_model.search([], order="id asc")
        refs_map = self._collect_plan_references(plans)
        log_model = self.env["ninassofts.stale.analytic.plan.cleanup.log"]
        cleaned = 0
        skipped = 0
        for plan in plans:
            refs = refs_map.get(plan.id, [])
            ref_count = sum(count for _model, _field, count in refs)
            if ref_count > 0:
                continue
            # Server-side recheck.
            refs_map2 = self._collect_plan_references(plan)
            refs2 = refs_map2.get(plan.id, [])
            ref_count2 = sum(count for _model, _field, count in refs2)
            if ref_count2 > 0:
                log_model.create({
                    "plan_name": plan.display_name or plan.name or str(plan.id),
                    "plan_id_snapshot": plan.id,
                    "action": "skipped",
                    "reference_count": ref_count2,
                    "reference_summary": self._format_reference_summary(refs2),
                    "details": _("Cron skipped: references detected during server-side recheck."),
                })
                skipped += 1
                continue
            plan_name = plan.display_name or plan.name or str(plan.id)
            plan_id_snapshot = plan.id
            try:
                if self._plan_supports_active(plan):
                    plan.write({"active": False})
                    action = "archived"
                    details = _("Cron archived plan after server-side recheck confirmed no references.")
                else:
                    refs_map3 = self._collect_plan_references(plan)
                    refs3 = refs_map3.get(plan.id, [])
                    ref_count3 = sum(count for _m, _f, count in refs3)
                    if ref_count3 > 0:
                        skipped += 1
                        continue
                    plan.unlink()
                    action = "deleted"
                    details = _("Cron deleted plan after server-side recheck confirmed no references and no active field exists.")
                log_model.create({
                    "plan_name": plan_name,
                    "plan_id_snapshot": plan_id_snapshot,
                    "action": action,
                    "reference_count": 0,
                    "reference_summary": _("No references found."),
                    "details": details,
                })
                cleaned += 1
            except Exception as exc:
                _logger.exception("Cron failed to clean stale analytic plan %s (%s)", plan_id_snapshot, plan_name)
                log_model.create({
                    "plan_name": plan_name,
                    "plan_id_snapshot": plan_id_snapshot,
                    "action": "error",
                    "reference_count": 0,
                    "reference_summary": _("No references found at recheck time."),
                    "details": _("Cron cleanup failed: %s") % str(exc),
                })
        _logger.info("Stale analytic plan cleanup cron finished. cleaned=%s skipped=%s", cleaned, skipped)


class StaleAnalyticPlanCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.analytic.plan.cleanup.wizard.line"
    _description = "Stale Analytic Plan Cleanup Wizard Line"
    _order = "is_stale desc, reference_count asc, plan_name asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.analytic.plan.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    plan_id = fields.Many2one(
        comodel_name="account.analytic.plan",
        string="Analytic Plan",
        ondelete="set null",
        readonly=True,
    )
    plan_name = fields.Char(string="Plan Name", readonly=True)
    reference_count = fields.Integer(string="Reference Count", readonly=True)
    reference_summary = fields.Text(string="Reference Summary", readonly=True)
    is_stale = fields.Boolean(string="Stale", readonly=True)
    can_archive = fields.Boolean(string="Can Archive", readonly=True)
    can_delete = fields.Boolean(string="Can Delete", readonly=True)
    selected = fields.Boolean(string="Select")
    proposed_action = fields.Selection(
        selection=[
            ("archive", "Archive"),
            ("delete", "Delete"),
            ("skip", "Skip"),
        ],
        string="Proposed Action",
        readonly=True,
    )


