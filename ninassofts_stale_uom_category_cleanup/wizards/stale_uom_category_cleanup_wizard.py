import base64
import csv
import io

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StaleUomCategoryCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.uom.category.cleanup.wizard"
    _description = "Stale UoM Category Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.uom.category.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    stale_count = fields.Integer(string="Stale Categories", compute="_compute_counts")
    selected_count = fields.Integer(string="Selected", compute="_compute_counts")
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    @api.depends("line_ids", "line_ids.selected", "line_ids.is_stale")
    def _compute_counts(self):
        for wizard in self:
            wizard.stale_count = len(wizard.line_ids.filtered("is_stale"))
            wizard.selected_count = len(wizard.line_ids.filtered(lambda l: l.selected and l.is_stale))

    def _check_admin(self):
        if self.env.is_superuser():
            return
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only system administrators can clean UoM categories."))

    def _iter_category_reference_fields(self):
        """Yield (model_name, field_name, field) for fields referencing uom.category.

        Defensive registry scan. Excludes this wizard's own transient models to
        avoid self-references during preview.
        """
        excluded_models = {
            self._name,
            "ninassofts.stale.uom.category.cleanup.wizard.line",
        }
        for model_name, model in self.env.registry.models.items():
            if model_name in excluded_models:
                continue
            if not getattr(model, "_auto", False):
                continue
            if getattr(model, "_transient", False):
                continue
            # Skip abstract models
            if getattr(model, "_abstract", False):
                continue
            try:
                model_fields = model._fields
            except Exception:
                continue
            for field_name, field in model_fields.items():
                comodel = getattr(field, "comodel_name", None)
                if comodel != "uom.category":
                    continue
                field_type = getattr(field, "type", None)
                if field_type not in ("many2one", "many2many"):
                    continue
                # Skip technical inverse/related-only? keep stored/regular fields.
                # We include non-stored many2one only if store is True by default;
                # to be defensive, include all but handle errors at query time.
                yield model_name, field_name, field

    def _get_category_references(self, category_id):
        """Return (total_count, details) of records referencing a uom.category."""
        total = 0
        details = []
        for model_name, field_name, field in self._iter_category_reference_fields():
            try:
                model = self.env[model_name]
            except KeyError:
                continue
            if field_name not in model._fields:
                continue
            domain = [(field_name, "in", [category_id])] if field.type == "many2many" else [(field_name, "=", category_id)]
            try:
                count = model.sudo().search_count(domain)
            except Exception:
                # Defensive: if a model cannot be queried safely, treat as unknown reference
                # by reporting an error marker and blocking cleanup.
                details.append(f"{model_name}.{field_name}: ERROR")
                total += 1
                continue
            if count:
                details.append(f"{model_name}.{field_name}: {count}")
                total += count
        return total, details

    def _is_category_stale(self, category):
        """A category is stale only when no record references it."""
        count, _details = self._get_category_references(category.id)
        return count == 0

    def action_scan(self):
        self._check_admin()
        self.ensure_one()
        Category = self.env["uom.category"].sudo()
        # Include archived categories too if active field exists.
        if "active" in Category._fields:
            categories = Category.with_context(active_test=False).search([])
        else:
            categories = Category.search([])

        lines_vals = []
        for category in categories:
            ref_count, details = self._get_category_references(category.id)
            is_stale = ref_count == 0
            has_uom = False
            # Explicit defensive check for uom.uom.category_id (required by spec)
            try:
                Uom = self.env["uom.uom"].sudo()
                if "category_id" in Uom._fields:
                    has_uom = bool(Uom.with_context(active_test=False).search_count([("category_id", "=", category.id)]))
            except Exception:
                has_uom = True
            if has_uom:
                is_stale = False
                # Ensure uom.uom detail is visible
                uom_detail = f"uom.uom.category_id: {Uom.with_context(active_test=False).search_count([('category_id', '=', category.id)])}"
                if uom_detail not in details:
                    details.insert(0, uom_detail)
                ref_count = max(ref_count, 1)

            lines_vals.append(
                Command.create({
                    "category_id": category.id,
                    "category_name": category.display_name or category.name or str(category.id),
                    "reference_count": ref_count,
                    "reference_summary": "\n".join(details) if details else _("No references found."),
                    "is_stale": is_stale,
                    "selected": is_stale,
                    "active_snapshot": bool(getattr(category, "active", True)) if "active" in category._fields else True,
                })
            )

        self.line_ids.unlink()
        self.write({
            "line_ids": lines_vals,
            "scanned": True,
            "export_file": False,
            "export_filename": False,
        })

        self.env["ninassofts.stale.uom.category.cleanup.log"].sudo().create({
            "category_name": _("SCAN"),
            "category_id_snapshot": 0,
            "action_taken": "preview",
            "reference_summary": _("Scanned %s categories, found %s stale candidate(s).") % (
                len(categories),
                len([v for v in lines_vals if v[2]["is_stale"]]),
            ),
            "detail": _("Dry-run preview only. No data was modified."),
            "user_id": self.env.user.id,
            "company_id": self.env.company.id,
        })

        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _cleanup_one_category(self, category, line):
        """Clean a single category with server-side recheck. Returns (action, detail)."""
        ref_count, details = self._get_category_references(category.id)
        # Explicit uom.uom guard
        Uom = self.env["uom.uom"].sudo()
        uom_count = 0
        if "category_id" in Uom._fields:
            uom_count = Uom.with_context(active_test=False).search_count([("category_id", "=", category.id)])
        if uom_count:
            return "skipped", _("Blocked: category still has %s UoM(s).") % uom_count
        if ref_count:
            return "skipped", _("Blocked: references found during recheck: %s") % ", ".join(details)

        if "active" in category._fields:
            if category.active:
                category.sudo().write({"active": False})
                return "archived", _("Category archived (active set to False).")
            return "skipped", _("Category already archived and has no references.")

        # No active field: only unlink when still unused (rechecked above)
        category_name = category.display_name or category.name or str(category.id)
        category_id = category.id
        category.sudo().unlink()
        return "deleted", _("Category '%s' (ID %s) deleted because no active field exists and no references were found.") % (category_name, category_id)

    def action_cleanup_selected(self):
        self._check_admin()
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run Scan first to generate a dry-run preview."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.is_stale)
        if not selected_lines:
            raise UserError(_("No stale category selected for cleanup."))

        Log = self.env["ninassofts.stale.uom.category.cleanup.log"].sudo()
        cleaned = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            cat_id = line.category_id.id
            if not cat_id:
                Log.create({
                    "category_name": line.category_name or _("Unknown"),
                    "category_id_snapshot": 0,
                    "action_taken": "skipped",
                    "reference_summary": line.reference_summary,
                    "detail": _("Category no longer exists; skipped."),
                    "user_id": self.env.user.id,
                    "company_id": self.env.company.id,
                })
                skipped += 1
                continue

            # Recheck on fresh record (include archived if active field exists)
            CategoryModel = self.env["uom.category"].sudo()
            if "active" in CategoryModel._fields:
                CategoryModel = CategoryModel.with_context(active_test=False)
            category = CategoryModel.browse(cat_id)
            if not category.exists():
                Log.create({
                    "category_name": line.category_name or _("Unknown"),
                    "category_id_snapshot": cat_id,
                    "action_taken": "skipped",
                    "reference_summary": line.reference_summary,
                    "detail": _("Category no longer exists; skipped."),
                    "user_id": self.env.user.id,
                    "company_id": self.env.company.id,
                })
                skipped += 1
                continue

            try:
                action, detail = self._cleanup_one_category(category, line)
            except Exception as exc:
                Log.create({
                    "category_name": line.category_name or category.display_name or str(category.id),
                    "category_id_snapshot": category.id,
                    "action_taken": "error",
                    "reference_summary": line.reference_summary,
                    "detail": _("Cleanup failed: %s") % str(exc),
                    "user_id": self.env.user.id,
                    "company_id": self.env.company.id,
                })
                errors += 1
                continue

            Log.create({
                "category_name": line.category_name or str(category.id),
                "category_id_snapshot": line.category_id.id if line.category_id.exists() else category.id,
                "action_taken": action,
                "reference_summary": line.reference_summary,
                "detail": detail,
                "user_id": self.env.user.id,
                "company_id": self.env.company.id,
            })
            if action in ("archived", "deleted"):
                cleaned += 1
            else:
                skipped += 1

        # Refresh preview after action
        next_action = self.action_scan()
        message = _("Cleanup finished: %s cleaned, %s skipped, %s errors.") % (cleaned, skipped, errors)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale UoM Category Cleanup"),
                "message": message,
                "type": "warning" if (errors or skipped) else "success",
                "sticky": True,
                "next": next_action,
            },
        }

    def action_export_csv(self):
        self._check_admin()
        self.ensure_one()
        if not self.scanned:
            raise UserError(_("Please run Scan first before exporting."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            _("Category ID"),
            _("Category Name"),
            _("Stale"),
            _("Selected"),
            _("Reference Count"),
            _("Reference Summary"),
            _("Active Snapshot"),
        ])
        for line in self.line_ids:
            writer.writerow([
                line.category_id.id or "",
                line.category_name or "",
                "yes" if line.is_stale else "no",
                "yes" if line.selected else "no",
                line.reference_count,
                (line.reference_summary or "").replace("\n", " | "),
                "yes" if line.active_snapshot else "no",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_uom_categories_preview.csv"
        self.write({
            "export_file": content,
            "export_filename": filename,
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def cron_scan_stale_uom_categories(self):
        """Safe dry-run scan for cron (no cleanup). Cron is inactive by default."""
        wizard = self.create({})
        wizard.action_scan()
        return True


class StaleUomCategoryCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.uom.category.cleanup.wizard.line"
    _description = "Stale UoM Category Cleanup Wizard Line"
    _order = "is_stale desc, reference_count asc, category_name asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.uom.category.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    category_id = fields.Many2one(
        "uom.category",
        string="UoM Category",
        readonly=True,
        ondelete="set null",
    )
    category_name = fields.Char(string="Category Name", readonly=True)
    reference_count = fields.Integer(string="Reference Count", readonly=True)
    reference_summary = fields.Text(string="References", readonly=True)
    is_stale = fields.Boolean(string="Stale", readonly=True)
    selected = fields.Boolean(string="Select")
    active_snapshot = fields.Boolean(string="Was Active", readonly=True)

    @api.onchange("is_stale")
    def _onchange_is_stale(self):
        for line in self:
            if not line.is_stale:
                line.selected = False
