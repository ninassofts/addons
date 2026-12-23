import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StaleAccountTaxGroupCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.account.tax.group.cleanup.wizard"
    _description = "Stale Account Tax Group Cleanup Wizard"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Optional company filter. Leave empty to scan all companies.",
    )
    include_inactive = fields.Boolean(
        string="Include Inactive Groups",
        default=True,
        help="If the tax group model has an active field, include archived groups in the scan.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.account.tax.group.cleanup.wizard.line",
        "wizard_id",
        string="Scan Results",
    )
    candidate_count = fields.Integer(
        string="Candidate Count",
        compute="_compute_counts",
    )
    reference_count_total = fields.Integer(
        string="Referenced Count",
        compute="_compute_counts",
    )
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)
    summary = fields.Text(string="Summary", readonly=True)

    @api.depends("line_ids.status")
    def _compute_counts(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids.filtered(lambda l: l.status == "candidate"))
            wizard.reference_count_total = len(wizard.line_ids.filtered(lambda l: l.status == "has_references"))

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only system administrators can run the stale tax group cleanup."))

    def _get_tax_group_model(self):
        model_name = "account.tax.group"
        if model_name not in self.env:
            raise UserError(_("The model '%s' is not available in this database.") % model_name)
        return self.env[model_name].sudo()

    def _iter_reference_fields(self):
        """Return (model_name, field_name, field) for M2o/M2m fields targeting account.tax.group.

        Defensive registry scan. Excludes transient/abstract models and this module's own
        log field to avoid self-references blocking cleanup.
        """
        result = []
        registry = self.env.registry
        for model_name, model_cls in registry.items():
            if not model_name or model_name.startswith("_"):
                continue
            # Skip transient/abstract models
            if getattr(model_cls, "_transient", False):
                continue
            if not getattr(model_cls, "_auto", True):
                continue
            try:
                model = self.env[model_name]
            except Exception:
                continue
            for field_name, field in model._fields.items():
                if field.type not in ("many2one", "many2many"):
                    continue
                if getattr(field, "comodel_name", None) != "account.tax.group":
                    continue
                # Exclude own log reference to avoid self-locking history rows.
                if model_name == "ninassofts.stale.account.tax.group.cleanup.log" and field_name == "tax_group_id":
                    continue
                # Exclude wizard line reference (transient, already skipped, but defensive)
                if model_name == "ninassofts.stale.account.tax.group.cleanup.wizard.line":
                    continue
                result.append((model_name, field_name, field))
        # Ensure the main known field is considered even if registry iteration behaved unexpectedly.
        # (The scan above should already include it.)
        return result

    def _count_references_for_group(self, group, reference_fields):
        """Return (total_count, details_lines) for a tax group."""
        total = 0
        details = []
        group_id = group.id
        for model_name, field_name, field in reference_fields:
            try:
                model = self.env[model_name].sudo()
                # Skip if model has no table backing in practice
                if not model._auto or model._transient:
                    continue
                if field_name not in model._fields:
                    continue
                if field.type == "many2one":
                    domain = [(field_name, "=", group_id)]
                elif field.type == "many2many":
                    domain = [(field_name, "in", [group_id])]
                else:
                    continue
                count = model.search_count(domain)
            except Exception as exc:
                # Defensive: do not fail whole scan because of an exotic model/field.
                details.append(f"{model_name}.{field_name}: ERROR ({exc})")
                # Treat as a reference to be safe (do not propose deletion on scan error).
                total += 1
                continue
            if count:
                total += count
                details.append(f"{model_name}.{field_name}: {count}")
        return total, details

    def _get_group_domain(self):
        self.ensure_one()
        domain = []
        if self.company_id:
            # account.tax.group usually has company_id; be defensive.
            tg_model = self._get_tax_group_model()
            if "company_id" in tg_model._fields:
                domain.append(("company_id", "=", self.company_id.id))
        return domain

    def _log_action(self, group, action, reason, details, dry_run=False, group_name=None, company_id=None):
        name = group_name or (group.display_name if group.exists() else False) or (group.name if group.exists() else False) or str(group.id or "")
        company = company_id
        if company is None and group.exists() and "company_id" in group._fields and group.company_id:
            company = group.company_id.id
        self.env["ninassofts.stale.account.tax.group.cleanup.log"].sudo().create(
            {
                "tax_group_name": name or _("Unknown"),
                "tax_group_id": group.id if group.exists() else False,
                "company_id": company or False,
                "action": action,
                "reason": reason,
                "details": details,
                "dry_run": dry_run,
                "user_id": self.env.user.id,
                "run_at": fields.Datetime.now(),
            }
        )

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()
        tg_model = self._get_tax_group_model()
        reference_fields = self._iter_reference_fields()

        domain = self._get_group_domain()
        # Include inactive groups when possible/asked.
        ctx = dict(self.env.context, active_test=False)
        if self.include_inactive:
            groups = tg_model.with_context(ctx).search(domain)
        else:
            groups = tg_model.search(domain)

        lines_commands = [(5, 0, 0)]
        candidate_count = 0
        referenced_count = 0
        for group in groups:
            ref_count, details = self._count_references_for_group(group, reference_fields)
            is_candidate = ref_count == 0
            status = "candidate" if is_candidate else "has_references"
            if is_candidate:
                candidate_count += 1
            else:
                referenced_count += 1
            details_text = "\n".join(details) if details else _("No linked records found.")
            lines_commands.append(
                (
                    0,
                    0,
                    {
                        "tax_group_id": group.id,
                        "tax_group_name": group.display_name or group.name or str(group.id),
                        "company_id": group.company_id.id if "company_id" in group._fields and group.company_id else False,
                        "reference_count": ref_count,
                        "reference_details": details_text,
                        "status": status,
                        "selected": is_candidate,
                        "action_note": _("Candidate for cleanup") if is_candidate else _("Has linked records"),
                    },
                )
            )
            self._log_action(
                group=group,
                action="preview",
                reason=_("Dry-run scan"),
                details=details_text,
                dry_run=True,
            )

        summary = _(
            "Scan completed. Groups scanned: %(total)s. Candidates (no linked records): %(candidates)s. "
            "Groups with references: %(referenced)s. Reference fields scanned: %(fields)s."
        ) % {
            "total": len(groups),
            "candidates": candidate_count,
            "referenced": referenced_count,
            "fields": len(reference_fields),
        }
        self.write(
            {
                "line_ids": lines_commands,
                "summary": summary,
                "export_file": False,
                "export_filename": False,
            }
        )
        return self._action_open_wizard()

    def _action_open_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale Account Tax Group Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _cleanup_one_group(self, group):
        """Archive or delete a single group after server-side recheck. Returns (action, reason)."""
        if not group.exists():
            return ("skipped", _("Tax group no longer exists."))

        reference_fields = self._iter_reference_fields()
        ref_count, details = self._count_references_for_group(group, reference_fields)
        if ref_count > 0:
            detail_text = "\n".join(details)
            return ("skipped", _("Server-side recheck found linked records; cleanup skipped.\n%s") % detail_text)

        # Prefer archive if active field exists.
        if "active" in group._fields:
            # If already archived, still report as archived/skipped gracefully.
            if hasattr(group, "active") and not group.active:
                return ("skipped", _("Tax group is already archived and has no linked records."))
            group.write({"active": False})
            return ("archived", _("Tax group archived (active field available)."))

        # No active field: unlink only when still unused (rechecked above).
        group_name = group.display_name or group.name or str(group.id)
        group.unlink()
        return ("deleted", _("Tax group deleted because no active field exists and no linked records were found (%s).") % group_name)

    def action_clean_selected(self):
        self.ensure_one()
        self._check_admin_access()
        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("Please select at least one candidate line to clean."))

        cleaned = 0
        skipped = 0
        errors = 0
        for line in selected_lines:
            group = line.tax_group_id.sudo()
            if not group.exists():
                line.write({"status": "skipped", "action_note": _("Tax group no longer exists."), "selected": False})
                self._log_action(
                    group=group,
                    action="skipped",
                    reason=_("Selected group no longer exists"),
                    details=line.tax_group_name or "",
                    dry_run=False,
                    group_name=line.tax_group_name,
                    company_id=line.company_id.id if line.company_id else False,
                )
                skipped += 1
                continue

            # Refresh reference count server-side before action.
            try:
                ref_count, details = self._count_references_for_group(group, self._iter_reference_fields())
                line.write(
                    {
                        "reference_count": ref_count,
                        "reference_details": "\n".join(details) if details else _("No linked records found."),
                    }
                )
                if ref_count > 0:
                    msg = _("Server-side recheck found linked records; cleanup skipped.")
                    line.write({"status": "has_references", "selected": False, "action_note": msg})
                    self._log_action(
                        group=group,
                        action="skipped",
                        reason=msg,
                        details=line.reference_details or "",
                        dry_run=False,
                    )
                    skipped += 1
                    continue

                group_name = group.display_name or group.name or str(group.id)
                group_company_id = group.company_id.id if "company_id" in group._fields and group.company_id else False
                action, reason = self._cleanup_one_group(group)
                if action in ("archived", "deleted"):
                    line.write({"status": "cleaned", "selected": False, "action_note": reason})
                    self._log_action(
                        group=group,
                        action=action,
                        reason=reason,
                        details=line.reference_details or "",
                        dry_run=False,
                        group_name=group_name,
                        company_id=group_company_id,
                    )
                    cleaned += 1
                else:
                    line.write({"status": "skipped", "selected": False, "action_note": reason})
                    self._log_action(
                        group=group,
                        action="skipped",
                        reason=reason,
                        details=line.reference_details or "",
                        dry_run=False,
                        group_name=group_name,
                        company_id=group_company_id,
                    )
                    skipped += 1
            except Exception as exc:
                errors += 1
                msg = _("Error during cleanup: %s") % exc
                line.write({"status": "error", "action_note": msg})
                # Use sudo().exists() safe group for logging
                try:
                    self._log_action(group=group, action="error", reason=_("Cleanup failed"), details=str(exc), dry_run=False)
                except Exception:
                    # Last-resort: do not block UI on logging failure.
                    pass

        self.summary = _(
            "Cleanup completed. Cleaned: %(cleaned)s. Skipped: %(skipped)s. Errors: %(errors)s."
        ) % {
            "cleaned": cleaned,
            "skipped": skipped,
            "errors": errors,
        }
        return self._action_open_wizard()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There are no scan results to export. Run a scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "tax_group_id",
                "tax_group_name",
                "company",
                "reference_count",
                "status",
                "selected",
                "action_note",
                "reference_details",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.tax_group_id.id or "",
                    line.tax_group_name or "",
                    line.company_id.display_name if line.company_id else "",
                    line.reference_count,
                    line.status or "",
                    "yes" if line.selected else "no",
                    line.action_note or "",
                    (line.reference_details or "").replace("\n", " | "),
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_account_tax_group_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"export_file": content, "export_filename": filename})
        return self._action_open_wizard()

    @api.model
    def _cron_scan_stale_tax_groups(self):
        """Optional cron: dry-run scan only (no cleanup). Disabled by default."""
        wizard = self.create({})
        wizard.action_scan()
        return True


class StaleAccountTaxGroupCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.account.tax.group.cleanup.wizard.line"
    _description = "Stale Account Tax Group Cleanup Wizard Line"
    _order = "reference_count asc, tax_group_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.account.tax.group.cleanup.wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    tax_group_id = fields.Many2one(
        "account.tax.group",
        string="Tax Group",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    tax_group_name = fields.Char(string="Tax Group Name", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True, ondelete="set null")
    reference_count = fields.Integer(string="References", readonly=True, default=0)
    reference_details = fields.Text(string="Reference Details", readonly=True)
    selected = fields.Boolean(string="Select", default=False)
    status = fields.Selection(
        [
            ("candidate", "Candidate"),
            ("has_references", "Has References"),
            ("cleaned", "Cleaned"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Status",
        readonly=True,
        default="candidate",
    )
    action_note = fields.Char(string="Note", readonly=True)
