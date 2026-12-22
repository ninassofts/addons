import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StaleUtmSourceCleanupLine(models.TransientModel):
    _name = "ninassofts.stale.utm.source.cleanup.line"
    _description = "Stale UTM Source Cleanup Line"
    _order = "source_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.utm.source.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    source_id = fields.Many2one(
        "utm.source",
        string="UTM Source",
        readonly=True,
        ondelete="set null",
    )
    source_name = fields.Char(string="Source Name", readonly=True)
    reference_count = fields.Integer(string="References", readonly=True)
    reference_details = fields.Char(string="Reference Details", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
    cleanup_state = fields.Selection(
        [
            ("candidate", "Candidate"),
            ("cleaned", "Cleaned"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Status",
        default="candidate",
        readonly=True,
    )
    cleanup_note = fields.Char(string="Note", readonly=True)


class StaleUtmSourceCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.utm.source.cleanup.wizard"
    _description = "Stale UTM Source Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.utm.source.cleanup.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned_at = fields.Datetime(string="Scanned At", readonly=True)
    total_sources = fields.Integer(string="Total Sources Scanned", readonly=True)
    candidate_count = fields.Integer(string="Stale Candidates", readonly=True)
    cleaned_count = fields.Integer(string="Cleaned", readonly=True)
    skipped_count = fields.Integer(string="Skipped", readonly=True)
    log_id = fields.Many2one(
        "ninassofts.stale.utm.source.cleanup.log",
        string="Audit Log",
        readonly=True,
        ondelete="set null",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("preview", "Preview"),
            ("done", "Done"),
        ],
        default="draft",
        string="State",
        readonly=True,
    )

    # ------------------------------------------------------------------
    # Security / helpers
    # ------------------------------------------------------------------
    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only system administrators can run the stale UTM source cleanup."))

    def _get_reference_models(self):
        """Return model names that have a Many2one source_id pointing to utm.source.

        Defensive registry scan: excludes abstract/transient models and the
        utm.source model itself.
        """
        self.ensure_one()
        model_names = []
        for model_name, model_cls in self.env.registry.items():
            if model_name == "utm.source":
                continue
            field = model_cls._fields.get("source_id")
            if not field:
                continue
            if getattr(field, "type", None) != "many2one":
                continue
            if getattr(field, "comodel_name", None) != "utm.source":
                continue
            if model_cls._abstract or model_cls._transient:
                continue
            if not model_cls._auto:
                continue
            model = self.env.get(model_name)
            if model is None:
                continue
            model_names.append(model_name)
        # deterministic order for stable details/logs
        return sorted(set(model_names))

    def _collect_source_references(self, source_ids):
        """Count references per source across registry models.

        Returns:
            dict[int, dict[str, int]]: {source_id: {model_name: count}}
        """
        self.ensure_one()
        refs = {sid: {} for sid in source_ids}
        if not source_ids:
            return refs
        for model_name in self._get_reference_models():
            model = self.env[model_name]
            # Defensive: model may be unavailable in this DB schema state.
            try:
                groups = model.sudo().read_group(
                    domain=[("source_id", "in", source_ids)],
                    fields=["source_id"],
                    groupby=["source_id"],
                )
            except Exception:
                # Fall back to per-source search_count to stay safe.
                for source_id in source_ids:
                    try:
                        count = model.sudo().search_count([("source_id", "=", source_id)])
                    except Exception:
                        continue
                    if count:
                        refs[source_id][model_name] = count
                continue
            for group in groups:
                source_val = group.get("source_id")
                if not source_val:
                    continue
                source_id = source_val[0] if isinstance(source_val, (list, tuple)) else source_val
                count = int(group.get("source_id_count", group.get("__count", 0)))
                if count:
                    refs.setdefault(source_id, {})[model_name] = count
        return refs

    def _format_reference_details(self, model_counts):
        if not model_counts:
            return ""
        parts = [f"{model}={count}" for model, count in sorted(model_counts.items())]
        return ", ".join(parts)

    def _is_source_archivable(self):
        """Return True if utm.source supports archiving via an 'active' field."""
        return "active" in self.env["utm.source"]._fields

    def _create_log(self, action_type, total_candidates, cleaned_count, skipped_count, details):
        self.ensure_one()
        return self.env["ninassofts.stale.utm.source.cleanup.log"].create(
            {
                "name": _("UTM Source Cleanup"),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "action_type": action_type,
                "total_candidates": total_candidates,
                "cleaned_count": cleaned_count,
                "skipped_count": skipped_count,
                "details": details or "",
            }
        )

    def _build_details_text(self, lines):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["source_id", "source_name", "references", "status", "note", "reference_details"])
        for line in lines:
            writer.writerow(
                [
                    line.source_id.id if line.source_id else "",
                    line.source_name or "",
                    line.reference_count,
                    line.cleanup_state,
                    line.cleanup_note or "",
                    line.reference_details or "",
                ]
            )
        return buffer.getvalue()

    def _reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()

        source_model = self.env["utm.source"].with_context(active_test=False)
        sources = source_model.search([])
        refs = self._collect_source_references(sources.ids)

        stale_lines = []
        stale_count = 0
        for source in sources:
            model_counts = refs.get(source.id, {})
            ref_count = sum(model_counts.values())
            if ref_count > 0:
                continue
            stale_count += 1
            stale_lines.append(
                {
                    "source_id": source.id,
                    "source_name": source.display_name,
                    "reference_count": 0,
                    "reference_details": "",
                    "selected": True,
                    "cleanup_state": "candidate",
                    "cleanup_note": "",
                }
            )

        self.line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in stale_lines]
        details = _(
            "Dry-run preview: scanned %(total)s UTM sources, found %(stale)s stale candidate(s) with no linked records.",
            total=len(sources),
            stale=stale_count,
        )
        log = self._create_log(
            action_type="dry_run",
            total_candidates=stale_count,
            cleaned_count=0,
            skipped_count=0,
            details=details,
        )
        self.write(
            {
                "state": "preview",
                "scanned_at": fields.Datetime.now(),
                "total_sources": len(sources),
                "candidate_count": stale_count,
                "cleaned_count": 0,
                "skipped_count": 0,
                "log_id": log.id,
            }
        )
        return self._reload()

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if self.state not in ("preview", "done"):
            raise UserError(_("Run the dry-run preview before cleaning."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.cleanup_state == "candidate" and l.source_id)
        if not selected_lines:
            raise UserError(_("No selected stale source to clean."))

        source_ids = selected_lines.mapped("source_id").ids
        refs = self._collect_source_references(source_ids)
        archivable = self._is_source_archivable()

        cleaned = 0
        skipped = 0
        for line in selected_lines:
            source = line.source_id.exists()
            if not source:
                line.write(
                    {
                        "cleanup_state": "skipped",
                        "cleanup_note": _("Source no longer exists."),
                        "selected": False,
                    }
                )
                skipped += 1
                continue

            model_counts = refs.get(source.id, {})
            ref_count = sum(model_counts.values())
            if ref_count > 0:
                line.write(
                    {
                        "cleanup_state": "skipped",
                        "reference_count": ref_count,
                        "reference_details": self._format_reference_details(model_counts),
                        "cleanup_note": _("Skipped: linked records detected during server-side recheck."),
                        "selected": False,
                    }
                )
                skipped += 1
                continue

            try:
                if archivable:
                    # Archive only when the active field exists on the target version.
                    source.sudo().write({"active": False})
                    action_note = _("Archived (active field available).")
                else:
                    # No active field on utm.source in Odoo 18: unlink only after recheck.
                    source.sudo().unlink()
                    action_note = _("Deleted (no active field on utm.source).")
                line.write(
                    {
                        "cleanup_state": "cleaned",
                        "cleanup_note": action_note,
                        "selected": False,
                    }
                )
                cleaned += 1
            except Exception as exc:
                line.write(
                    {
                        "cleanup_state": "error",
                        "cleanup_note": _("Cleanup failed: %s") % str(exc),
                        "selected": False,
                    }
                )
                skipped += 1

        details = self._build_details_text(self.line_ids)
        log = self._create_log(
            action_type="cleanup",
            total_candidates=len(self.line_ids),
            cleaned_count=cleaned,
            skipped_count=skipped,
            details=details,
        )
        self.write(
            {
                "state": "done",
                "cleaned_count": cleaned,
                "skipped_count": skipped,
                "log_id": log.id,
            }
        )
        return self._reload()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run the dry-run first."))

        csv_content = self._build_details_text(self.line_ids)
        filename = "stale_utm_sources_preview.csv"
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": base64.b64encode(csv_content.encode("utf-8")),
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "text/csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_cleanup_stale_utm_sources(self):
        """Cron entry point (disabled by default).

        Scans for stale utm.source records and cleans them safely with
        server-side recheck. Intended for administrators who explicitly enable it.
        """
        if not self.env.user.has_group("base.group_system"):
            # Cron usually runs as admin; keep an explicit guard.
            raise AccessError(_("Only system administrators can run the stale UTM source cleanup."))

        wizard = self.create({})
        sources = self.env["utm.source"].with_context(active_test=False).search([])
        refs = wizard._collect_source_references(sources.ids)
        archivable = wizard._is_source_archivable()
        cleaned = 0
        skipped = 0
        detail_rows = []
        for source in sources:
            model_counts = refs.get(source.id, {})
            ref_count = sum(model_counts.values())
            if ref_count > 0:
                continue
            # Server-side recheck at action time
            fresh_refs = wizard._collect_source_references([source.id]).get(source.id, {})
            fresh_count = sum(fresh_refs.values())
            if fresh_count > 0:
                skipped += 1
                detail_rows.append(
                    [source.id, source.display_name, fresh_count, "skipped", "Linked records detected on recheck", wizard._format_reference_details(fresh_refs)]
                )
                continue
            try:
                if archivable:
                    source.sudo().write({"active": False})
                    note = "Archived"
                else:
                    source.sudo().unlink()
                    note = "Deleted"
                cleaned += 1
                detail_rows.append([source.id, source.display_name, 0, "cleaned", note, ""])
            except Exception as exc:
                skipped += 1
                detail_rows.append([source.id, source.display_name, 0, "error", str(exc), ""])

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["source_id", "source_name", "references", "status", "note", "reference_details"])
        for row in detail_rows:
            writer.writerow(row)
        wizard._create_log(
            action_type="cron",
            total_candidates=len(detail_rows),
            cleaned_count=cleaned,
            skipped_count=skipped,
            details=buffer.getvalue(),
        )
        return True
