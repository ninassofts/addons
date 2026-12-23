import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StaleUomCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.uom.cleanup.wizard"
    _description = "Stale UoM Cleanup Wizard"

    name_filter = fields.Char(
        string="Name Contains",
        help="Optional case-insensitive filter on the unit of measure name.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.uom.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    total_found = fields.Integer(string="UoMs Found", readonly=True)
    preview_done = fields.Boolean(default=False)
    note = fields.Char(readonly=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_uom_reference_fields(self):
        """Return stored Many2one/Many2many fields referencing uom.uom.

        Defensive registry scan:
        - scans all registry models
        - skips transient/abstract models and models without a DB table
        - keeps only stored relational fields whose comodel is uom.uom
        - excludes wizard transient models implicitly
        """
        # Ensure the caller can at least read UoMs.
        self.env["uom.uom"].check_access_rights("read")
        ref_fields = []
        seen = set()
        for model_name, model in self.env.registry.models.items():
            if not model_name or not isinstance(model_name, str):
                continue
            if getattr(model, "_transient", False) or getattr(model, "_abstract", False):
                continue
            if not getattr(model, "_auto", True):
                continue
            fields_map = getattr(model, "_fields", None)
            if not fields_map:
                continue
            for fname, field in fields_map.items():
                ftype = getattr(field, "type", None)
                if ftype not in ("many2one", "many2many"):
                    continue
                if getattr(field, "comodel_name", None) != "uom.uom":
                    continue
                # Only stored fields are reliably searchable via ORM.
                if not getattr(field, "store", False):
                    continue
                key = (model_name, fname)
                if key in seen:
                    continue
                seen.add(key)
                ref_fields.append((model_name, fname, ftype))
        # Stable order for deterministic logs/tests.
        ref_fields.sort()
        return ref_fields

    @api.model
    def _count_uom_references(self, uom, ref_fields):
        """Return (total_count, details, safe).

        safe=False means a reference check could not be completed; caller must
        treat the UoM as NOT unused.
        """
        total = 0
        details = []
        safe = True
        for model_name, fname, _ftype in ref_fields:
            try:
                model_env = self.env[model_name]
            except Exception:
                safe = False
                details.append("%s.%s: CHECK FAILED (model unavailable)" % (model_name, fname))
                continue
            try:
                # search_count works for both many2one and many2many.
                count = model_env.search_count([(fname, "in", uom.ids)])
            except Exception:
                # Fail safe: if we cannot verify, do not allow cleanup.
                safe = False
                details.append("%s.%s: CHECK FAILED (search error)" % (model_name, fname))
                _logger.warning(
                    "Stale UoM cleanup: failed to check %s.%s for uom_id=%s",
                    model_name,
                    fname,
                    uom.id,
                    exc_info=True,
                )
                continue
            if count:
                total += count
                details.append("%s.%s: %s" % (model_name, fname, count))
        return total, details, safe

    @api.model
    def _is_uom_unused(self, uom, ref_fields):
        total, details, safe = self._count_uom_references(uom, ref_fields)
        if not safe:
            # Fail safe: unknown means not unused.
            return False, total, details, safe
        return total == 0, total, details, safe

    @api.model
    def _get_unused_uoms(self, name_filter=None):
        Uom = self.env["uom.uom"]
        domain = []
        if name_filter:
            domain.append(("name", "ilike", name_filter.strip()))
        # Defensively include inactive UoMs too when the 'active' field exists,
        # so stale archived records can also be reviewed.
        if "active" in Uom._fields:
            domain = [("active", "in", [True, False])] + domain
        uoms = Uom.search(domain, order="name, id")
        ref_fields = self._get_uom_reference_fields()
        if not ref_fields:
            # No installed model declares a stored relation to uom.uom.
            # This means no record can reference UoMs; log and proceed safely.
            _logger.warning(
                "Stale UoM cleanup: no stored Many2one/Many2many reference field to "
                "uom.uom found in registry; proceeding with empty reference set."
            )
        unused = Uom.browse()
        ref_counts = {}
        for uom in uoms:
            is_unused, total, _details, safe = self._is_uom_unused(uom, ref_fields)
            if is_unused and safe:
                unused |= uom
                ref_counts[uom.id] = total
        return unused, ref_counts, ref_fields

    def _create_log(self, mode, found=0, cleaned=0, skipped=0, detail=""):
        self.ensure_one()
        return self.env["ninassofts.stale.uom.cleanup.log"].create(
            {
                "name": _("Stale UoM Cleanup - %s") % fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": mode,
                "name_filter": self.name_filter or False,
                "total_found": found,
                "total_cleaned": cleaned,
                "total_skipped": skipped,
                "detail": detail or False,
            }
        )

    def _reload_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _uom_display_payload(self, uom):
        """Defensively extract display values for uom.uom."""
        category_name = ""
        if "category_id" in uom._fields and uom.category_id:
            category_name = uom.category_id.display_name
        uom_type = ""
        if "uom_type" in uom._fields:
            uom_type = uom.uom_type or ""
        return {
            "uom_name": uom.display_name,
            "category_name": category_name,
            "uom_type": uom_type,
        }

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _populate_preview(self):
        self.ensure_one()
        unused_uoms, _counts, ref_fields = self._get_unused_uoms(self.name_filter)

        # Reset lines.
        self.line_ids.unlink()
        lines_vals = []
        for uom in unused_uoms:
            vals = {
                "wizard_id": self.id,
                "uom_id": uom.id,
                "reference_count": 0,
                "selected": True,
            }
            vals.update(self._uom_display_payload(uom))
            lines_vals.append(vals)
        if lines_vals:
            self.env["ninassofts.stale.uom.cleanup.wizard.line"].create(lines_vals)

        self.write(
            {
                "total_found": len(unused_uoms),
                "preview_done": True,
                "note": _("%s unused unit(s) of measure found.") % len(unused_uoms),
            }
        )
        return unused_uoms, ref_fields

    def action_preview(self):
        self.ensure_one()
        unused_uoms, ref_fields = self._populate_preview()

        detail_lines = [
            _("Dry-run preview"),
            _("Name filter: %s") % (self.name_filter or _("(none)")),
            _("Reference fields checked (%s):") % len(ref_fields),
        ]
        for model_name, fname, ftype in ref_fields:
            detail_lines.append("- %s.%s (%s)" % (model_name, fname, ftype))
        detail_lines.append(_("Unused UoMs found: %s") % len(unused_uoms))
        for uom in unused_uoms:
            detail_lines.append("- [%s] %s" % (uom.id, uom.display_name))
        self._create_log(mode="dry_run", found=len(unused_uoms), detail="\n".join(detail_lines))
        return self._reload_action()

    def action_cleanup(self):
        self.ensure_one()
        if not self.preview_done:
            raise UserError(_("Please run Preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.uom_id)
        if not selected_lines:
            raise UserError(_("No selected unit of measure to clean."))

        Uom = self.env["uom.uom"]
        has_active = "active" in Uom._fields
        ref_fields = self._get_uom_reference_fields()
        if not ref_fields:
            _logger.warning(
                "Stale UoM cleanup: no stored reference field to uom.uom found; "
                "proceeding with empty reference set (no model can reference UoMs)."
            )

        cleaned = []
        skipped = []
        for line in selected_lines:
            uom = line.uom_id.exists()
            if not uom:
                skipped.append(_("(missing UoM) id=%s") % line.uom_id.id)
                continue

            # Server-side recheck at action time.
            is_unused, total, details, safe = self._is_uom_unused(uom, ref_fields)
            if not safe or not is_unused:
                if not safe:
                    reason = _("reference check could not be completed")
                else:
                    reason = _("%s linked record(s)") % total
                skipped.append(_("%s (skipped: %s)") % (uom.display_name, reason))
                if details:
                    skipped.append(_("  References: %s") % "; ".join(details))
                continue

            try:
                if has_active:
                    # Archive unused UoM; safe and reversible.
                    if uom.active:
                        uom.write({"active": False})
                        cleaned.append(_("%s (archived)") % uom.display_name)
                    else:
                        cleaned.append(_("%s (already archived)") % uom.display_name)
                else:
                    # No active field: only delete when still unused (rechecked above).
                    uom_name = uom.display_name
                    uom.unlink()
                    cleaned.append(_("%s (deleted)") % uom_name)
            except Exception as exc:
                _logger.warning(
                    "Stale UoM cleanup: failed to clean uom_id=%s", uom.id, exc_info=True
                )
                skipped.append(
                    _("%s (skipped: cleanup error: %s)") % (uom.display_name, str(exc))
                )

        detail_lines = [
            _("Cleanup executed"),
            _("Name filter: %s") % (self.name_filter or _("(none)")),
            _("Reference fields checked: %s") % len(ref_fields),
            _("Selected: %s") % len(selected_lines),
            _("Cleaned: %s") % len(cleaned),
            _("Skipped: %s") % len(skipped),
            "",
            _("Cleaned UoMs:"),
        ]
        detail_lines.extend(["- %s" % item for item in cleaned] or ["- %s" % _("(none)")])
        detail_lines.append("")
        detail_lines.append(_("Skipped UoMs:"))
        detail_lines.extend(["- %s" % item for item in skipped] or ["- %s" % _("(none)")])

        self._create_log(
            mode="cleanup",
            found=len(self.line_ids),
            cleaned=len(cleaned),
            skipped=len(skipped),
            detail="\n".join(detail_lines),
        )

        # Refresh preview to reflect current state.
        self.action_preview()
        self.note = _(
            "Cleanup done: %s cleaned, %s skipped. Preview refreshed."
        ) % (len(cleaned), len(skipped))
        return self._reload_action()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No lines to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["uom_id", "uom_name", "category", "uom_type", "reference_count", "selected"])
        for line in self.line_ids:
            writer.writerow(
                [
                    line.uom_id.id if line.uom_id else "",
                    line.uom_name or "",
                    line.category_name or "",
                    line.uom_type or "",
                    line.reference_count,
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_uoms_preview.csv"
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
    def _cron_cleanup_stale_uoms(self):
        """Optional cron (disabled by default): clean unused UoMs.

        Safe by design:
        - only UoMs with no linked records (defensive registry scan)
        - server-side recheck per record
        - archive if active field exists, else unlink
        - logs summary
        """
        unused_uoms, _counts, ref_fields = self._get_unused_uoms(name_filter=None)
        Uom = self.env["uom.uom"]
        has_active = "active" in Uom._fields
        cleaned = 0
        skipped = 0
        details = [
            _("Cron cleanup"),
            _("Reference fields checked: %s") % len(ref_fields),
            _("Unused UoMs found: %s") % len(unused_uoms),
        ]
        for uom in unused_uoms:
            uom = uom.exists()
            if not uom:
                skipped += 1
                continue
            is_unused, total, ref_details, safe = self._is_uom_unused(uom, ref_fields)
            if not safe or not is_unused:
                skipped += 1
                if not safe:
                    details.append(_("- %s skipped (reference check failed)") % uom.display_name)
                else:
                    details.append(
                        _("- %s skipped (%s linked record(s))") % (uom.display_name, total)
                    )
                continue
            try:
                if has_active:
                    if uom.active:
                        uom.write({"active": False})
                    cleaned += 1
                    details.append(_("- %s archived") % uom.display_name)
                else:
                    name = uom.display_name
                    uom.unlink()
                    cleaned += 1
                    details.append(_("- %s deleted") % name)
            except Exception as exc:
                skipped += 1
                details.append(_("- %s skipped (cleanup error: %s)") % (uom.display_name, str(exc)))
                _logger.warning(
                    "Stale UoM cleanup cron: failed to clean uom_id=%s", uom.id, exc_info=True
                )

        self.env["ninassofts.stale.uom.cleanup.log"].create(
            {
                "name": _("Stale UoM Cleanup - Cron - %s") % fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": "cron",
                "name_filter": False,
                "total_found": len(unused_uoms),
                "total_cleaned": cleaned,
                "total_skipped": skipped,
                "detail": "\n".join(details),
            }
        )


class StaleUomCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.uom.cleanup.wizard.line"
    _description = "Stale UoM Cleanup Wizard Line"
    _order = "uom_name, id"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.uom.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    uom_id = fields.Many2one(
        comodel_name="uom.uom",
        string="Unit of Measure",
        required=False,
        ondelete="set null",
        readonly=True,
    )
    uom_name = fields.Char(string="UoM Name", readonly=True)
    category_name = fields.Char(string="Category", readonly=True)
    uom_type = fields.Char(string="Type", readonly=True)
    reference_count = fields.Integer(string="Linked Records", readonly=True)
    selected = fields.Boolean(default=True)
