import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StaleProductCategoryCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.category.cleanup.wizard"
    _description = "Stale Product Category Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.category.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    total_candidates = fields.Integer(
        string="Candidates",
        compute="_compute_totals",
    )
    selected_count = fields.Integer(
        string="Selected",
        compute="_compute_totals",
    )
    stale_count = fields.Integer(
        string="Stale (No References)",
        compute="_compute_totals",
    )
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.depends("line_ids", "line_ids.selected", "line_ids.is_stale")
    def _compute_totals(self):
        for wizard in self:
            wizard.total_candidates = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))
            wizard.stale_count = len(wizard.line_ids.filtered("is_stale"))

    # ------------------------------------------------------------------
    # Defensive reference scan
    # ------------------------------------------------------------------

    @api.model
    def _get_category_reference_fields(self):
        """Return registry fields referencing product.category.

        Defensive scan across all models. Excludes self-referential fields on
        product.category (parent_id/child_id) and transient wizard/line models.
        """
        result = []
        category_model = self.env["product.category"]
        for model_name, model in self.env.registry.items():
            if model_name not in self.env:
                continue
            if model_name.startswith("ninassofts.stale.category.cleanup.wizard"):
                continue
            if model._transient:
                continue
            for field_name, field in model._fields.items():
                if field.comodel_name != "product.category":
                    continue
                if field.type not in ("many2one", "many2many", "one2many"):
                    continue
                if model_name == "product.category" and field_name in ("parent_id", "child_id"):
                    continue
                if getattr(field, "automatic", False) and field.type == "one2many":
                    # One2many is the inverse side; the real reference is the many2one.
                    # Keep it defensive by including only if it is not the category's own children.
                    # For other models it can still indicate a link, so include.
                    pass
                result.append((model_name, field_name, field.type))
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for item in result:
            if item not in seen:
                seen.add(item)
                unique.append(item)
        return unique

    @api.model
    def _collect_category_references(self, category_ids):
        """Return {category_id: [(model, field, type, count), ...]}."""
        refs = {cid: [] for cid in category_ids}
        if not category_ids:
            return refs
        ref_fields = self._get_category_reference_fields()
        for model_name, field_name, field_type in ref_fields:
            model = self.env.get(model_name)
            if model is None:
                continue
            if field_name not in model._fields:
                continue
            # Skip models without table (abstract) or inaccessible
            if model._abstract or model._transient:
                continue
            field_obj = model._fields[field_name]
            if not getattr(field_obj, "store", True):
                # Non-stored fields are not reliably searchable/countable.
                continue
            try:
                for cid in category_ids:
                    try:
                        count = model.with_context(active_test=False).search_count(
                            [(field_name, "in", [cid])]
                        )
                    except Exception:
                        # Some fields/models may not support this domain; skip safely.
                        count = 0
                    if count:
                        refs[cid].append((model_name, field_name, field_type, count))
            except Exception as exc:
                _logger.warning(
                    "Stale category cleanup: failed to scan %s.%s (%s): %s",
                    model_name,
                    field_name,
                    field_type,
                    exc,
                )
        return refs

    @api.model
    def _is_category_stale(self, category, references_map):
        """A category is stale when it has no children and no external references."""
        if category.child_id:
            return False, [("product.category", "child_id", "one2many", len(category.child_id))]
        refs = references_map.get(category.id, [])
        return (len(refs) == 0), refs

    def _format_reference_details(self, refs):
        if not refs:
            return ""
        parts = []
        for model_name, field_name, field_type, count in refs:
            parts.append(f"{model_name}.{field_name} ({field_type}): {count}")
        return "\n".join(parts)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_scan(self):
        self.ensure_one()
        category_model = self.env["product.category"].with_context(active_test=False)
        all_categories = category_model.search([])
        references_map = self._collect_category_references(all_categories.ids)

        lines_commands = [fields.Command.clear()]
        for category in all_categories:
            is_stale, refs = self._is_category_stale(category, references_map)
            has_children = bool(category.child_id)
            ref_count = sum(count for _, _, _, count in refs)
            details = self._format_reference_details(refs)
            is_archived = ("active" in category._fields and not category.active)
            if has_children:
                recommendation = "excluded_has_children"
            elif not is_stale:
                recommendation = "excluded_has_references"
            else:
                recommendation = "archive" if "active" in category._fields else "delete"
            if is_stale and is_archived:
                status = _("Already archived (no references)")
                selected = False
            elif is_stale:
                status = _("Candidate")
                selected = True
            else:
                status = _("Excluded")
                selected = False
            lines_commands.append(
                fields.Command.create(
                    {
                        "category_id": category.id,
                        "category_display_name": category.display_name,
                        "category_complete_name": getattr(category, "complete_name", False) or category.display_name,
                        "has_children": has_children,
                        "is_stale": is_stale,
                        "reference_count": ref_count,
                        "reference_details": details,
                        "recommended_action": recommendation,
                        "selected": selected,
                        "status": status,
                    }
                )
            )

        self.write(
            {
                "line_ids": lines_commands,
                "scanned": True,
                "export_file": False,
                "export_filename": False,
            }
        )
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

    def _get_selected_stale_lines(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.selected and l.is_stale and l.category_id)
        if not lines:
            raise UserError(_("Please select at least one stale category to clean."))
        return lines

    def _cleanup_one_category(self, category):
        """Safely clean one category. Returns (action_taken, reason, ref_count, details)."""
        category = category.with_context(active_test=False)
        if not category.exists():
            return "skipped", _("Category no longer exists."), 0, ""

        # Server-side recheck
        references_map = self._collect_category_references([category.id])
        is_stale, refs = self._is_category_stale(category, references_map)
        ref_count = sum(count for _, _, _, count in refs)
        details = self._format_reference_details(refs)

        if not is_stale:
            if category.child_id:
                return "skipped", _("Category has child categories."), ref_count, details
            return "skipped", _("Category has linked records."), ref_count, details

        has_active = "active" in category._fields
        if has_active:
            if category.active:
                category.write({"active": False})
                return "archived", _("Archived because no external references were found."), ref_count, details
            return "skipped", _("Category is already archived and has no external references."), ref_count, details

        # No active field: unlink only when still unused
        display = category.display_name
        category.unlink()
        return "unlinked", _("Deleted because no active field exists and no external references were found."), 0, details

    def action_cleanup_selected(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the scan before cleaning up categories."))
        lines = self._get_selected_stale_lines()
        log_model = self.env["ninassofts.stale.category.cleanup.log"]
        cleaned = 0
        skipped = 0
        errors = 0

        for line in lines:
            category = line.category_id.with_context(active_test=False)
            category_snapshot_id = category.id
            category_name = line.category_display_name or (category.display_name if category.exists() else "")
            category_complete = line.category_complete_name or getattr(category, "complete_name", "") or category_name
            try:
                action_taken, reason, ref_count, details = self._cleanup_one_category(category)
                log_model.create(
                    {
                        "category_id_snapshot": category_snapshot_id,
                        "category_display_name": category_name,
                        "category_complete_name": category_complete,
                        "action_taken": action_taken,
                        "reason": reason,
                        "reference_count": ref_count,
                        "reference_details": details,
                        "user_id": self.env.user.id,
                        "company_id": self.env.company.id,
                    }
                )
                line.write(
                    {
                        "status": reason,
                        "reference_count": ref_count,
                        "reference_details": details,
                        "selected": False,
                        "is_stale": action_taken not in ("archived", "unlinked"),
                    }
                )
                if action_taken in ("archived", "unlinked"):
                    cleaned += 1
                else:
                    skipped += 1
            except Exception as exc:
                errors += 1
                _logger.exception(
                    "Stale category cleanup failed for category %s (%s)",
                    category_snapshot_id,
                    category_name,
                )
                log_model.create(
                    {
                        "category_id_snapshot": category_snapshot_id,
                        "category_display_name": category_name,
                        "category_complete_name": category_complete,
                        "action_taken": "error",
                        "reason": str(exc),
                        "reference_count": line.reference_count,
                        "reference_details": line.reference_details,
                        "user_id": self.env.user.id,
                        "company_id": self.env.company.id,
                    }
                )
                line.write({"status": _("Error: %s") % exc, "selected": False})

        # Refresh scan to reflect current state
        self.action_scan()
        # Show summary in status via notification-like message by returning reload
        # Keep the wizard open; the log contains details.
        message = _(
            "Cleanup finished. Cleaned: %(cleaned)s, Skipped: %(skipped)s, Errors: %(errors)s.",
            cleaned=cleaned,
            skipped=skipped,
            errors=errors,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Product Category Cleanup"),
                "message": message,
                "type": "warning" if errors else "success",
                "sticky": False,
                "next": self._action_reload(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run the scan before exporting."))
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Category ID",
                "Category",
                "Complete Name",
                "Has Children",
                "Stale",
                "Reference Count",
                "Reference Details",
                "Recommended Action",
                "Selected",
                "Status",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.category_id.id or "",
                    line.category_display_name or "",
                    line.category_complete_name or "",
                    "Yes" if line.has_children else "No",
                    "Yes" if line.is_stale else "No",
                    line.reference_count,
                    (line.reference_details or "").replace("\n", " | "),
                    line.recommended_action or "",
                    "Yes" if line.selected else "No",
                    line.status or "",
                ]
            )
        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_product_categories_preview.csv"
        self.write({"export_file": content, "export_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=export_file&filename_field=export_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    @api.model
    def action_cron_cleanup(self):
        """Cron entry point: scan and safely clean stale categories.

        Disabled by default. When enabled by an admin, it only cleans categories
        that pass the server-side safety recheck (no children, no external refs).
        """
        _logger.info("Stale product category cleanup cron started.")
        wizard = self.create({})
        wizard.action_scan()
        stale_lines = wizard.line_ids.filtered(lambda l: l.is_stale and l.category_id)
        if not stale_lines:
            _logger.info("Stale product category cleanup cron: no stale categories found.")
            return
        # Select all stale lines and reuse the same safe cleanup path.
        stale_lines.write({"selected": True})
        # Call cleanup logic directly to avoid UI notification return.
        log_model = self.env["ninassofts.stale.category.cleanup.log"]
        cleaned = skipped = errors = 0
        for line in stale_lines:
            category = line.category_id.with_context(active_test=False)
            category_snapshot_id = category.id
            category_name = line.category_display_name or (category.display_name if category.exists() else "")
            category_complete = line.category_complete_name or getattr(category, "complete_name", "") or category_name
            try:
                action_taken, reason, ref_count, details = wizard._cleanup_one_category(category)
                log_model.create(
                    {
                        "category_id_snapshot": category_snapshot_id,
                        "category_display_name": category_name,
                        "category_complete_name": category_complete,
                        "action_taken": action_taken,
                        "reason": reason,
                        "reference_count": ref_count,
                        "reference_details": details,
                        "user_id": self.env.user.id,
                        "company_id": self.env.company.id,
                    }
                )
                if action_taken in ("archived", "unlinked"):
                    cleaned += 1
                else:
                    skipped += 1
            except Exception as exc:
                errors += 1
                _logger.exception(
                    "Stale category cleanup cron failed for category %s (%s)",
                    category_snapshot_id,
                    category_name,
                )
                log_model.create(
                    {
                        "category_id_snapshot": category_snapshot_id,
                        "category_display_name": category_name,
                        "category_complete_name": category_complete,
                        "action_taken": "error",
                        "reason": str(exc),
                        "reference_count": line.reference_count,
                        "reference_details": line.reference_details,
                        "user_id": self.env.user.id,
                        "company_id": self.env.company.id,
                    }
                )
        _logger.info(
            "Stale product category cleanup cron finished. cleaned=%s skipped=%s errors=%s",
            cleaned,
            skipped,
            errors,
        )


class StaleProductCategoryCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.category.cleanup.wizard.line"
    _description = "Stale Product Category Cleanup Wizard Line"
    _order = "is_stale desc, reference_count asc, category_complete_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.category.cleanup.wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    category_id = fields.Many2one(
        "product.category",
        string="Category",
        ondelete="set null",
        readonly=True,
    )
    category_display_name = fields.Char(string="Category Name", readonly=True)
    category_complete_name = fields.Char(string="Complete Name", readonly=True)
    has_children = fields.Boolean(string="Has Children", readonly=True)
    is_stale = fields.Boolean(string="Stale", readonly=True)
    reference_count = fields.Integer(string="References", readonly=True)
    reference_details = fields.Text(string="Reference Details", readonly=True)
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("delete", "Delete"),
            ("excluded_has_children", "Excluded (Children)"),
            ("excluded_has_references", "Excluded (References)"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select")
    status = fields.Char(string="Status", readonly=True)
