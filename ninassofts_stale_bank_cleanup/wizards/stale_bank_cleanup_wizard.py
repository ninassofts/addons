import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleBankCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.bank.cleanup.wizard"
    _description = "Stale Bank Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.bank.cleanup.wizard.line",
        "wizard_id",
        string="Banks",
    )
    stale_count = fields.Integer(string="Stale Banks", compute="_compute_counts")
    used_count = fields.Integer(string="Used Banks", compute="_compute_counts")
    total_scanned = fields.Integer(string="Total Scanned", compute="_compute_counts")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    scan_done = fields.Boolean(string="Scan Done", default=False)

    @api.depends("line_ids.is_stale")
    def _compute_counts(self):
        for wizard in self:
            wizard.total_scanned = len(wizard.line_ids)
            wizard.stale_count = len(wizard.line_ids.filtered("is_stale"))
            wizard.used_count = wizard.total_scanned - wizard.stale_count

    # ------------------------------------------------------------------
    # Registry scan helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_excluded_models(self):
        """Models owned by this module that may reference res.bank but must not
        block cleanup decisions (transient wizard lines, audit logs)."""
        return {
            "ninassofts.stale.bank.cleanup.wizard",
            "ninassofts.stale.bank.cleanup.wizard.line",
            "ninassofts.stale.bank.cleanup.log",
        }

    @api.model
    def _collect_res_bank_reference_fields(self):
        """Return list of (model_name, field_name, field_type) for fields that
        reference res.bank. Defensive scan across the registry."""
        refs = []
        excluded = self._get_excluded_models()
        for model_name, model in self.env.registry.models.items():
            if model_name in excluded:
                continue
            if model._transient:
                continue
            if not model._auto:
                continue
            for field_name, field in model._fields.items():
                if field_name in ("id", "__last_update", "display_name"):
                    continue
                if getattr(field, "comodel_name", None) != "res.bank":
                    continue
                if field.type not in ("many2one", "many2many"):
                    continue
                # Skip computed non-stored fields to avoid false positives / errors.
                if field.compute and not field.store:
                    continue
                refs.append((model_name, field_name, field.type))
        # Ensure res.partner.bank.bank_id is always considered when present.
        partner_bank = self.env.registry.models.get("res.partner.bank")
        if partner_bank and "bank_id" in partner_bank._fields:
            key = ("res.partner.bank", "bank_id", partner_bank._fields["bank_id"].type)
            if key not in refs:
                refs.append(key)
        return refs

    @api.model
    def _count_bank_references(self, bank_ids, reference_fields=None):
        """Count linked records per bank.

        Returns:
            dict: {bank_id: {"count": int, "details": [str]}}
        """
        if reference_fields is None:
            reference_fields = self._collect_res_bank_reference_fields()
        result = {bank_id: {"count": 0, "details": []} for bank_id in bank_ids}
        if not bank_ids:
            return result
        for model_name, field_name, field_type in reference_fields:
            model = self.env.get(model_name)
            if model is None:
                continue
            if field_name not in model._fields:
                continue
            try:
                if field_type == "many2one":
                    domain = [(field_name, "in", bank_ids)]
                elif field_type == "many2many":
                    domain = [(field_name, "in", bank_ids)]
                else:
                    continue
                groups = model._read_group(
                    domain=domain,
                    groupby=[field_name],
                    aggregates=["__count"],
                )
            except Exception:
                # Defensive: skip models/fields that cannot be queried safely.
                continue
            for group_val, count in groups:
                if not group_val:
                    continue
                bank_id = group_val.id
                if bank_id not in result:
                    continue
                count_int = int(count or 0)
                if count_int <= 0:
                    continue
                result[bank_id]["count"] += count_int
                result[bank_id]["details"].append(
                    "%s.%s=%s" % (model_name, field_name, count_int)
                )
        return result

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_scan(self):
        self.ensure_one()
        Bank = self.env["res.bank"]
        # Include archived banks too when active field exists.
        if "active" in Bank._fields:
            banks = Bank.with_context(active_test=False).search([])
        else:
            banks = Bank.search([])

        bank_ids = banks.ids
        reference_fields = self._collect_res_bank_reference_fields()
        ref_map = self._count_bank_references(bank_ids, reference_fields=reference_fields)

        lines = []
        for bank in banks:
            info = ref_map.get(bank.id, {"count": 0, "details": []})
            linked_count = int(info["count"])
            details = ", ".join(info["details"])
            is_stale = linked_count == 0
            is_active = bool(bank.active) if "active" in bank._fields else True
            lines.append((0, 0, {
                "bank_id": bank.id,
                "bank_name": bank.name or "",
                "bank_bic": getattr(bank, "bic", False) or "",
                "bank_active": is_active,
                "linked_count": linked_count,
                "link_details": details,
                "is_stale": is_stale,
                "selected": is_stale and is_active,
            }))

        self.line_ids.unlink()
        self.write({
            "line_ids": lines,
            "scan_done": True,
            "csv_file": False,
            "csv_filename": False,
        })
        return self._action_reload()

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_cleanup_selected(self):
        self.ensure_one()
        if not self.scan_done:
            raise UserError(_("Please run the scan before cleaning up banks."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.bank_id)
        if not selected_lines:
            raise UserError(_("No bank selected for cleanup."))

        # Server-side recheck on current selection.
        bank_ids = selected_lines.mapped("bank_id").ids
        ref_map = self._count_bank_references(bank_ids)
        log_model = self.env["ninassofts.stale.bank.cleanup.log"]
        now = fields.Datetime.now()

        for line in selected_lines:
            bank = line.bank_id.exists()
            if not bank:
                log_model.create({
                    "bank_id": False,
                    "bank_name": line.bank_name,
                    "bank_bic": line.bank_bic,
                    "action_taken": "skipped",
                    "reason": _("Bank no longer exists."),
                    "details": line.link_details or "",
                    "linked_count": line.linked_count,
                    "run_at": now,
                })
                continue

            info = ref_map.get(bank.id, {"count": 0, "details": []})
            linked_count = int(info["count"])
            details = ", ".join(info["details"])

            if linked_count > 0:
                log_model.create({
                    "bank_id": bank.id,
                    "bank_name": bank.name or line.bank_name,
                    "bank_bic": getattr(bank, "bic", False) or line.bank_bic,
                    "action_taken": "skipped",
                    "reason": _("Bank has linked records; cleanup skipped."),
                    "details": details,
                    "linked_count": linked_count,
                    "run_at": now,
                })
                continue

            if "active" in bank._fields:
                if bank.active:
                    bank.write({"active": False})
                    action_taken = "archived"
                    reason = _("Bank archived because no linked records were found.")
                else:
                    action_taken = "skipped"
                    reason = _("Bank was already archived and has no linked records.")
            else:
                bank_name = bank.name or line.bank_name
                bank_bic = getattr(bank, "bic", False) or line.bank_bic
                # Final safety: recheck right before unlink.
                final_info = self._count_bank_references([bank.id]).get(bank.id, {"count": 0, "details": []})
                if int(final_info["count"]) > 0:
                    log_model.create({
                        "bank_id": bank.id,
                        "bank_name": bank_name,
                        "bank_bic": bank_bic,
                        "action_taken": "skipped",
                        "reason": _("Bank gained linked records during cleanup; skipped."),
                        "details": ", ".join(final_info["details"]),
                        "linked_count": int(final_info["count"]),
                        "run_at": now,
                    })
                    continue
                bank_id = bank.id
                try:
                    bank.unlink()
                    log_model.create({
                        "bank_id": False,
                        "bank_name": bank_name,
                        "bank_bic": bank_bic,
                        "action_taken": "deleted",
                        "reason": _("Bank deleted because no active field exists and no linked records were found."),
                        "details": details,
                        "linked_count": 0,
                        "run_at": now,
                    })
                    continue
                except Exception as exc:
                    log_model.create({
                        "bank_id": bank_id,
                        "bank_name": bank_name,
                        "bank_bic": bank_bic,
                        "action_taken": "error",
                        "reason": _("Bank could not be deleted."),
                        "details": str(exc),
                        "linked_count": 0,
                        "run_at": now,
                    })
                    continue

            log_model.create({
                "bank_id": bank.id,
                "bank_name": bank.name or line.bank_name,
                "bank_bic": getattr(bank, "bic", False) or line.bank_bic,
                "action_taken": action_taken,
                "reason": reason,
                "details": details,
                "linked_count": linked_count,
                "run_at": now,
            })

        # Refresh preview after cleanup.
        return self.action_scan()

    def action_export_csv(self):
        self.ensure_one()
        if not self.scan_done:
            raise UserError(_("Please run the scan before exporting."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Bank ID",
            "Bank Name",
            "BIC/SWIFT",
            "Active",
            "Is Stale",
            "Selected",
            "Linked Records",
            "Link Details",
        ])
        for line in self.line_ids:
            writer.writerow([
                line.bank_id.id if line.bank_id else "",
                line.bank_name or "",
                line.bank_bic or "",
                "yes" if line.bank_active else "no",
                "yes" if line.is_stale else "no",
                "yes" if line.selected else "no",
                line.linked_count,
                line.link_details or "",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_bank_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({
            "csv_file": content,
            "csv_filename": filename,
        })
        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/?model=%s&id=%s&field=csv_file"
                "&filename_field=csv_filename&download=true"
            ) % (self._name, self.id),
            "target": "self",
        }

    @api.model
    def cron_cleanup_stale_banks(self):
        """Cron-safe cleanup: scan banks and clean only those with no links.
        This method is safe to run unattended but is disabled by default."""
        wizard = self.create({})
        wizard.action_scan()
        stale_lines = wizard.line_ids.filtered(lambda l: l.is_stale and l.bank_id)
        if not stale_lines:
            return True
        stale_lines.write({"selected": True})
        wizard.line_ids.filtered(lambda l: not l.is_stale).write({"selected": False})
        wizard.action_cleanup_selected()
        return True


class StaleBankCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.bank.cleanup.wizard.line"
    _description = "Stale Bank Cleanup Wizard Line"
    _order = "is_stale desc, linked_count asc, bank_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.bank.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    bank_id = fields.Many2one(
        "res.bank",
        string="Bank",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    bank_name = fields.Char(string="Bank Name", readonly=True)
    bank_bic = fields.Char(string="BIC/SWIFT", readonly=True)
    bank_active = fields.Boolean(string="Active", readonly=True, default=True)
    linked_count = fields.Integer(string="Linked Records", readonly=True)
    link_details = fields.Text(string="Link Details", readonly=True)
    is_stale = fields.Boolean(string="Stale", readonly=True)
    selected = fields.Boolean(string="Select")
