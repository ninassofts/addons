import base64
import csv
import io
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleIncotermCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.incoterm.cleanup.wizard"
    _description = "Stale Incoterm Cleanup Wizard"

    run_id = fields.Char(string="Run ID", readonly=True, default=lambda self: str(uuid.uuid4()))
    scanned = fields.Boolean(string="Scanned", readonly=True)
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.incoterm.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    total_found = fields.Integer(string="Unused Incoterms Found", compute="_compute_totals")
    total_selected = fields.Integer(string="Selected", compute="_compute_totals")
    note = fields.Text(
        string="Notes",
        readonly=True,
        default=lambda self: _(
            "Dry-run preview: only Incoterms with no linked records are listed. "
            "Cleanup rechecks server-side before archive/unlink."
        ),
    )

    @api.depends("line_ids", "line_ids.selected")
    def _compute_totals(self):
        for wizard in self:
            wizard.total_found = len(wizard.line_ids)
            wizard.total_selected = len(wizard.line_ids.filtered("selected"))

    def _get_incoterm_model(self):
        if "account.incoterms" not in self.env:
            raise UserError(_("The model 'account.incoterms' is not available on this database."))
        return self.env["account.incoterms"]

    def _get_reference_fields(self):
        """Return Many2one fields referencing account.incoterms, excluding this wizard."""
        ref_fields = []
        for model_name in self.env.registry:
            if model_name.startswith("ninassofts.stale.incoterm.cleanup.wizard"):
                continue
            try:
                model = self.env[model_name]
            except Exception:
                continue
            if model._transient or not model._auto:
                continue
            for field_name, field in model._fields.items():
                if getattr(field, "type", None) != "many2one":
                    continue
                comodel = getattr(field, "comodel_name", None) or getattr(field, "comodel", None)
                if comodel != "account.incoterms":
                    continue
                if not getattr(field, "store", False):
                    continue
                ref_fields.append((model_name, field_name))
        # Stable order for deterministic behavior.
        ref_fields = sorted(set(ref_fields))
        return ref_fields

    def _count_references(self, incoterm_ids, ref_fields=None):
        """Return {incoterm_id: {"count": int, "details": [str]}}."""
        if ref_fields is None:
            ref_fields = self._get_reference_fields()
        result = {incoterm_id: {"count": 0, "details": []} for incoterm_id in incoterm_ids}
        for model_name, field_name in ref_fields:
            model = self.env[model_name]
            try:
                # Use sudo-free search_count; access is admin-only anyway.
                counts = model._read_group(
                    domain=[(field_name, "in", incoterm_ids)],
                    groupby=[field_name],
                    aggregates=["__count"],
                )
            except Exception:
                # Defensive fallback for unexpected custom models/fields.
                # Keep scan safe by treating unreadable references as blocking.
                for incoterm_id in incoterm_ids:
                    try:
                        count = model.search_count([(field_name, "=", incoterm_id)])
                    except Exception:
                        count = 1
                    if count:
                        result[incoterm_id]["count"] += count
                        result[incoterm_id]["details"].append(
                            f"{model_name}.{field_name}:unknown({count})"
                        )
                continue
            for incoterm, count in counts:
                if not incoterm:
                    continue
                incoterm_id = incoterm.id
                if incoterm_id in result and count:
                    result[incoterm_id]["count"] += count
                    result[incoterm_id]["details"].append(f"{model_name}.{field_name}:{count}")
        return result

    def _get_cleanup_action(self, incoterm):
        if "active" in incoterm._fields:
            return "archive"
        return "unlink"

    def _log(self, action, incoterm=None, message=""):
        vals = {
            "action": action,
            "message": message,
            "run_id": self.run_id,
            "user_id": self.env.user.id,
        }
        if incoterm is not None:
            vals.update(
                {
                    "incoterm_name": incoterm.display_name or incoterm.name,
                    "incoterm_code": getattr(incoterm, "code", False) or False,
                    "incoterm_id_display": incoterm.id,
                }
            )
        return self.env["ninassofts.stale.incoterm.cleanup.log"].create(vals)

    def action_scan(self):
        self.ensure_one()
        incoterm_model = self._get_incoterm_model()
        # Include inactive records too if active field exists.
        if "active" in incoterm_model._fields:
            incoterms = incoterm_model.with_context(active_test=False).search([])
        else:
            incoterms = incoterm_model.search([])
        ref_fields = self._get_reference_fields()
        refs = self._count_references(incoterms.ids, ref_fields=ref_fields)

        self.line_ids.unlink()
        lines_vals = []
        unused_count = 0
        for incoterm in incoterms:
            info = refs.get(incoterm.id, {"count": 0, "details": []})
            if info["count"]:
                continue
            unused_count += 1
            lines_vals.append(
                {
                    "wizard_id": self.id,
                    "incoterm_id": incoterm.id,
                    "incoterm_name": incoterm.display_name or getattr(incoterm, "name", ""),
                    "incoterm_code": getattr(incoterm, "code", False) or False,
                    "is_active": bool(getattr(incoterm, "active", True)) if "active" in incoterm._fields else True,
                    "reference_count": 0,
                    "reference_summary": _("No linked records found (defensive registry scan)."),
                    "cleanup_action": self._get_cleanup_action(incoterm),
                    "selected": True,
                }
            )

        if lines_vals:
            self.env["ninassofts.stale.incoterm.cleanup.wizard.line"].create(lines_vals)

        self.scanned = True
        self._log(
            "scan",
            message=_(
                "Scan completed. Scanned %s incoterm(s), found %s unused candidate(s). Reference fields checked: %s."
            )
            % (
                len(incoterms),
                unused_count,
                ", ".join([f"{m}.{f}" for m, f in ref_fields]) or _("none"),
            ),
        )
        return self._reload_action()

    def _reload_action(self):
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ninassofts_stale_incoterm_cleanup.action_stale_incoterm_cleanup_wizard"
        )
        action["res_id"] = self.id
        return action

    def action_clean(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before cleaning."))
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one incoterm to clean."))

        ref_fields = self._get_reference_fields()
        archived = 0
        unlinked = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            incoterm = line.incoterm_id.exists()
            if not incoterm:
                line.write({"result": "skipped", "result_message": _("Incoterm no longer exists.")})
                self._log("skip", message=_("Incoterm ID %s no longer exists.") % line.incoterm_id_display)
                skipped += 1
                continue

            # Server-side recheck: never clean if any reference exists.
            refs = self._count_references([incoterm.id], ref_fields=ref_fields)
            info = refs.get(incoterm.id, {"count": 0, "details": []})
            if info["count"]:
                details = ", ".join(info["details"])
                msg = _("Skipped: linked records found during server-side recheck (%s).") % details
                line.write({"selected": False, "result": "skipped", "result_message": msg, "reference_count": info["count"], "reference_summary": details})
                self._log("skip", incoterm=incoterm, message=msg)
                skipped += 1
                continue

            try:
                if "active" in incoterm._fields:
                    if not incoterm.active:
                        msg = _("Already archived; no change.")
                        line.write({"result": "skipped", "result_message": msg})
                        self._log("skip", incoterm=incoterm, message=msg)
                        skipped += 1
                        continue
                    incoterm.write({"active": False})
                    msg = _("Archived safely (no linked records).")
                    line.write({"result": "archived", "result_message": msg, "is_active": False})
                    self._log("archive", incoterm=incoterm, message=msg)
                    archived += 1
                else:
                    # No active field: only unlink when still unused (rechecked above).
                    incoterm_name = incoterm.display_name or getattr(incoterm, "name", "")
                    incoterm_code = getattr(incoterm, "code", False) or False
                    incoterm_id = incoterm.id
                    incoterm.unlink()
                    msg = _("Deleted safely (no active field, no linked records).")
                    line.write({"result": "unlinked", "result_message": msg, "selected": False})
                    self.env["ninassofts.stale.incoterm.cleanup.log"].create(
                        {
                            "action": "unlink",
                            "message": msg,
                            "run_id": self.run_id,
                            "user_id": self.env.user.id,
                            "incoterm_name": incoterm_name,
                            "incoterm_code": incoterm_code,
                            "incoterm_id_display": incoterm_id,
                        }
                    )
                    unlinked += 1
            except Exception as exc:
                msg = _("Error during cleanup: %s") % str(exc)
                line.write({"result": "error", "result_message": msg})
                self._log("error", incoterm=incoterm.exists() or None, message=msg)
                errors += 1

        summary = _(
            "Cleanup finished. Archived: %s, Deleted: %s, Skipped: %s, Errors: %s."
        ) % (archived, unlinked, skipped, errors)
        self._log("scan", message=summary)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Incoterm Cleanup"),
                "message": summary,
                "type": "warning" if errors or skipped else "success",
                "sticky": bool(errors or skipped),
                "next": self._reload_action(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run the scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "incoterm_id",
                "name",
                "code",
                "active",
                "reference_count",
                "reference_summary",
                "proposed_action",
                "selected",
                "result",
                "result_message",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.incoterm_id.id or line.incoterm_id_display,
                    line.incoterm_name or "",
                    line.incoterm_code or "",
                    "yes" if line.is_active else "no",
                    line.reference_count,
                    line.reference_summary or "",
                    line.cleanup_action or "",
                    "yes" if line.selected else "no",
                    line.result or "",
                    line.result_message or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_incoterm_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": content,
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "text/csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    @api.model
    def _cron_cleanup_stale_incoterms(self):
        """Cron entry point (disabled by default). Scans and logs candidates only.

        The cron does not delete/archive automatically to avoid destructive surprises.
        It creates a dry-run scan log summary for administrators.
        """
        wizard = self.create({})
        incoterm_model = wizard._get_incoterm_model()
        if "active" in incoterm_model._fields:
            incoterms = incoterm_model.with_context(active_test=False).search([])
        else:
            incoterms = incoterm_model.search([])
        ref_fields = wizard._get_reference_fields()
        refs = wizard._count_references(incoterms.ids, ref_fields=ref_fields)
        unused = [incoterm for incoterm in incoterms if refs.get(incoterm.id, {}).get("count", 0) == 0]
        wizard._log(
            "scan",
            message=_(
                "Cron dry-run: scanned %s incoterm(s), %s unused candidate(s). No automatic cleanup performed."
            )
            % (len(incoterms), len(unused)),
        )
        return True


class StaleIncotermCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.incoterm.cleanup.wizard.line"
    _description = "Stale Incoterm Cleanup Wizard Line"
    _order = "incoterm_name, id"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.incoterm.cleanup.wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    incoterm_id = fields.Many2one(
        comodel_name="account.incoterms",
        string="Incoterm",
        required=False,
        ondelete="set null",
        readonly=True,
    )
    incoterm_id_display = fields.Integer(string="Incoterm ID", readonly=True)
    incoterm_name = fields.Char(string="Name", readonly=True)
    incoterm_code = fields.Char(string="Code", readonly=True)
    is_active = fields.Boolean(string="Active", readonly=True)
    reference_count = fields.Integer(string="References", readonly=True)
    reference_summary = fields.Char(string="Reference Summary", readonly=True)
    cleanup_action = fields.Selection(
        selection=[("archive", "Archive"), ("unlink", "Delete")],
        string="Proposed Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select")
    result = fields.Selection(
        selection=[
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Result",
        readonly=True,
    )
    result_message = fields.Text(string="Result Message", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("incoterm_id") and not vals.get("incoterm_id_display"):
                vals["incoterm_id_display"] = vals["incoterm_id"]
        return super().create(vals_list)
