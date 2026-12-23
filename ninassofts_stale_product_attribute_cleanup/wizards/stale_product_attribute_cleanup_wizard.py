import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StaleProductAttributeCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.product.attribute.cleanup.wizard"
    _description = "Stale Product Attribute Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.product.attribute.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    total_candidates = fields.Integer(string="Total Candidates", compute="_compute_totals")
    selected_count = fields.Integer(string="Selected", compute="_compute_totals")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    summary_message = fields.Text(string="Last Cleanup Summary", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_totals(self):
        for wizard in self:
            wizard.total_candidates = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can run stale product attribute cleanup."))

    def _is_archive_supported(self):
        return "active" in self.env["product.attribute"]._fields

    def _iter_attribute_reference_fields(self):
        """Yield (model_env, field_name, field_type) for fields referencing product.attribute.

        Excludes this module's own transient wizard line model to avoid self-references.
        """
        wizard_line_model = "ninassofts.stale.product.attribute.cleanup.wizard.line"
        for model_name, model in self.env.registry.items():
            if model_name == wizard_line_model:
                continue
            if model_name not in self.env:
                continue
            model_env = self.env[model_name]
            if model_env._abstract or model_env._transient:
                continue
            for field_name, field in model_env._fields.items():
                if field.type not in ("many2one", "many2many"):
                    continue
                if not getattr(field, "store", False):
                    continue
                if getattr(field, "comodel_name", None) != "product.attribute":
                    continue
                yield model_env, field_name, field.type

    def _count_field_reference(self, model_env, field_name, field_type, attribute_id):
        """Return reference count for one attribute on one field. -1 means unknown/error."""
        domain = [(field_name, "=", attribute_id)] if field_type == "many2one" else [(field_name, "in", [attribute_id])]
        try:
            return model_env.search_count(domain)
        except Exception:
            return -1

    def _get_reference_data(self, attribute):
        """Return reference data for an attribute.

        Keys:
            template_line_count: number of product.template.attribute.line refs
            owned_value_count: number of product.attribute.value refs (owned by attribute)
            other_refs: list of (model, field, count) for blocking external refs
        """
        data = {"template_line_count": 0, "owned_value_count": 0, "other_refs": []}
        for model_env, field_name, field_type in self._iter_attribute_reference_fields():
            count = self._count_field_reference(model_env, field_name, field_type, attribute.id)
            if count == 0:
                continue
            if model_env._name == "product.template.attribute.line" and field_name == "attribute_id":
                if count < 0:
                    data["other_refs"].append((model_env._name, field_name, count))
                else:
                    data["template_line_count"] += count
            elif model_env._name == "product.attribute.value" and field_name == "attribute_id":
                # Values belong to the attribute; they block deletion but not archiving.
                if count < 0:
                    data["other_refs"].append((model_env._name, field_name, count))
                else:
                    data["owned_value_count"] += count
            else:
                data["other_refs"].append((model_env._name, field_name, count))
        return data

    def _is_candidate(self, ref_data):
        # Candidate when no template lines and no external refs.
        # Owned attribute values are allowed (archive path handles them safely).
        return ref_data["template_line_count"] == 0 and not ref_data["other_refs"]

    def _format_reference_details(self, refs):
        if not refs:
            return _("No template attribute lines and no other references found.")
        parts = []
        for model_name, field_name, count in refs:
            if count < 0:
                parts.append(_("%s.%s: unable to inspect (treated as blocking)") % (model_name, field_name))
            else:
                parts.append("%s.%s: %s" % (model_name, field_name, count))
        return "\n".join(parts)

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()

        attribute_model = self.env["product.attribute"].with_context(active_test=False)
        attributes = attribute_model.search([], order="name, id")
        archive_supported = self._is_archive_supported()

        lines = []
        for attr in attributes:
            # Skip attributes already archived when archive is supported; they are already handled.
            if archive_supported and "active" in attr._fields and not attr.active:
                continue
            ref_data = self._get_reference_data(attr)
            if not self._is_candidate(ref_data):
                continue
            owned_value_count = ref_data.get("owned_value_count", 0)
            if archive_supported:
                recommended_action = "archive"
                selected = True
            elif owned_value_count == 0:
                recommended_action = "delete"
                selected = True
            else:
                recommended_action = "blocked"
                selected = False

            details = self._format_reference_details(ref_data["other_refs"])
            if owned_value_count:
                owned_msg = _("Owned attribute values: %s") % owned_value_count
                details = "%s\n%s" % (details, owned_msg) if details else owned_msg
            if recommended_action == "blocked":
                details = "%s\n%s" % (
                    details,
                    _("No active field available; deletion would cascade owned values. Manual review required."),
                )

            lines.append(
                (
                    0,
                    0,
                    {
                        "attribute_id": attr.id,
                        "attribute_name": attr.display_name or attr.name or "",
                        "template_line_count": ref_data["template_line_count"],
                        "other_reference_count": sum(max(c, 0) for _, _, c in ref_data["other_refs"]),
                        "reference_details": details,
                        "recommended_action": recommended_action,
                        "selected": selected,
                    },
                )
            )

        self.write(
            {
                "line_ids": [(5, 0, 0)] + lines,
                "scanned": True,
                "csv_file": False,
                "csv_filename": False,
                "summary_message": _("Scan completed. %s candidate(s) found.") % len(lines),
            }
        )
        return self._action_reload()

    def _action_reload(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _get_selected_lines(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("Please select at least one attribute to clean."))
        return selected

    def _recheck_attribute(self, attribute):
        """Server-side recheck before cleanup. Returns (safe, action, reason)."""
        if not attribute.exists():
            return False, "skipped", _("Attribute no longer exists.")

        ref_data = self._get_reference_data(attribute)
        if not self._is_candidate(ref_data):
            details = []
            if ref_data["template_line_count"]:
                details.append(_("Template attribute lines: %s") % ref_data["template_line_count"])
            if ref_data["other_refs"]:
                details.append(self._format_reference_details(ref_data["other_refs"]))
            reason = _("References found during server-side recheck.\n%s") % "\n".join(details)
            return False, "skipped", reason

        if self._is_archive_supported():
            reason = _("No template lines and no external references found. Safe to archive.")
            if ref_data["owned_value_count"]:
                reason = _(
                    "No template lines and no external references found. "
                    "Attribute owns %s value(s); archiving is safe."
                ) % ref_data["owned_value_count"]
            return True, "archive", reason

        # No active field: delete only when there are truly no refs at all, including owned values.
        if ref_data["owned_value_count"]:
            return (
                False,
                "skipped",
                _(
                    "No active field available and attribute still owns %s value(s); "
                    "deletion would cascade. Manual review required."
                )
                % ref_data["owned_value_count"],
            )
        return True, "delete", _("No references found and no active field available. Safe to delete.")

    def _cleanup_one_attribute(self, line, log_model):
        """Clean one wizard line. Returns action_taken string."""
        attribute = line.attribute_id.exists()
        attr_name = line.attribute_name or (attribute.display_name if attribute else _("Unknown"))
        attr_original_id = line.attribute_id.id or 0

        if not attribute:
            log_model.create(
                {
                    "attribute_name": attr_name,
                    "attribute_id_original": attr_original_id,
                    "action_taken": "skipped",
                    "details": _("Attribute no longer exists."),
                }
            )
            return "skipped"

        safe, action, reason = self._recheck_attribute(attribute)
        if not safe:
            log_model.create(
                {
                    "attribute_name": attr_name,
                    "attribute_id_original": attribute.id,
                    "action_taken": "skipped",
                    "details": reason,
                }
            )
            return "skipped"

        if action == "archive":
            attribute.write({"active": False})
            log_model.create(
                {
                    "attribute_name": attr_name,
                    "attribute_id_original": attribute.id,
                    "action_taken": "archived",
                    "details": reason,
                }
            )
            return "archived"

        if action == "delete":
            # Final recheck immediately before unlink.
            safe2, action2, reason2 = self._recheck_attribute(attribute)
            if not safe2 or action2 != "delete":
                log_model.create(
                    {
                        "attribute_name": attr_name,
                        "attribute_id_original": attribute.id,
                        "action_taken": "skipped",
                        "details": reason2 or _("Delete blocked by final recheck."),
                    }
                )
                return "skipped"
            attribute.unlink()
            log_model.create(
                {
                    "attribute_name": attr_name,
                    "attribute_id_original": attr_original_id,
                    "action_taken": "deleted",
                    "details": reason,
                }
            )
            return "deleted"

        log_model.create(
            {
                "attribute_name": attr_name,
                "attribute_id_original": attribute.id,
                "action_taken": "skipped",
                "details": reason,
            }
        )
        return "skipped"

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin_access()
        selected_lines = self._get_selected_lines()
        log_model = self.env["ninassofts.stale.product.attribute.cleanup.log"]

        counts = {"archived": 0, "deleted": 0, "skipped": 0}
        for line in selected_lines:
            result = self._cleanup_one_attribute(line, log_model)
            counts[result] = counts.get(result, 0) + 1

        # Refresh preview to reflect current state.
        self.action_scan()
        self.summary_message = _(
            "Cleanup completed. Archived: %(archived)s, Deleted: %(deleted)s, Skipped: %(skipped)s.",
            archived=counts["archived"],
            deleted=counts["deleted"],
            skipped=counts["skipped"],
        )
        return self._action_reload()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There are no preview lines to export. Run Scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Attribute ID",
                "Attribute Name",
                "Template Line Count",
                "Other Reference Count",
                "Recommended Action",
                "Selected",
                "Details",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.attribute_id.id if line.attribute_id else "",
                    line.attribute_name or "",
                    line.template_line_count,
                    line.other_reference_count,
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                    (line.reference_details or "").replace("\n", " | "),
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        self.write(
            {
                "csv_file": content,
                "csv_filename": "stale_product_attribute_cleanup_preview.csv",
            }
        )
        return self._action_reload()

    def action_select_all(self):
        self.ensure_one()
        self._check_admin_access()
        self.line_ids.write({"selected": True})
        return self._action_reload()

    def action_deselect_all(self):
        self.ensure_one()
        self._check_admin_access()
        self.line_ids.write({"selected": False})
        return self._action_reload()

    @api.model
    def _cron_cleanup_stale_product_attributes(self):
        """Cron entry point (disabled by default). Scans and cleans safe candidates."""
        self._check_admin_access()
        wizard = self.create({})
        wizard.action_scan()
        if not wizard.line_ids:
            return True
        log_model = self.env["ninassofts.stale.product.attribute.cleanup.log"]
        for line in wizard.line_ids:
            wizard._cleanup_one_attribute(line, log_model)
        return True


class StaleProductAttributeCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.product.attribute.cleanup.wizard.line"
    _description = "Stale Product Attribute Cleanup Wizard Line"
    _order = "attribute_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.product.attribute.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    attribute_id = fields.Many2one(
        "product.attribute",
        string="Product Attribute",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    attribute_name = fields.Char(string="Attribute Name", readonly=True)
    template_line_count = fields.Integer(string="Template Line References", readonly=True)
    other_reference_count = fields.Integer(string="Other References", readonly=True)
    reference_details = fields.Text(string="Details", readonly=True)
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("delete", "Delete"),
            ("blocked", "Blocked (Manual Review)"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select", default=True)
