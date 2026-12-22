import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StalePartnerTagCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.partner.tag.cleanup.wizard"
    _description = "Stale Partner Tag Cleanup Wizard"

    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.partner.tag.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    line_count = fields.Integer(string="Candidate Count", compute="_compute_line_count")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)

    @api.depends("line_ids")
    def _compute_line_count(self):
        for wizard in self:
            wizard.line_count = len(wizard.line_ids)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # Populate preview on open so the user gets an immediate dry-run.
        if "line_ids" in fields_list:
            res["line_ids"] = self._build_preview_commands()
        return res

    def _get_stale_categories(self):
        """Return partner categories with no linked partners.

        Uses active_test=False so the preview is explicit and we can decide
        the safest action per record. The domain targets categories whose
        partner_ids relation is empty.
        """
        Category = self.env["res.partner.category"].with_context(active_test=False)
        # Odoo domain: no linked partners.
        return Category.search([("partner_ids", "=", False)], order="name asc, id asc")

    def _build_preview_commands(self):
        commands = []
        category_model = self.env["res.partner.category"]
        has_active = "active" in category_model._fields
        has_child_ids = "child_ids" in category_model._fields
        for category in self._get_stale_categories():
            partner_count = len(category.partner_ids)
            child_count = len(category.child_ids) if has_child_ids else 0
            is_active = bool(category.active) if has_active else True
            if partner_count != 0:
                # Defensive: should not happen given the domain, but keep preview honest.
                continue
            if has_active:
                if is_active:
                    suggested_action = "archive"
                else:
                    # Already archived and still unused: safe to remove only if selected
                    # and still unused at execution time.
                    suggested_action = "unlink"
            else:
                suggested_action = "unlink"
            note = ""
            if child_count:
                note = _("Has %s child tag(s); cleanup will be skipped unless children are handled.") % child_count
            commands.append(
                (
                    0,
                    0,
                    {
                        "selected": bool(suggested_action == "archive" and not child_count),
                        "category_id": category.id,
                        "tag_name": category.display_name or category.name or ("#%s" % category.id),
                        "partner_count": partner_count,
                        "parent_name": category.parent_id.display_name if category.parent_id else False,
                        "active_value": "active" if is_active else "archived" if has_active else "n/a",
                        "suggested_action": suggested_action,
                        "note": note,
                    },
                )
            )
        return commands

    def action_refresh_preview(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({"line_ids": self._build_preview_commands(), "csv_file": False, "csv_filename": False})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _check_admin(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators can clean up partner tags."))

    def _log_action(self, category, action_taken, note):
        self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
            {
                "run_at": fields.Datetime.now(),
                "user_id": self.env.user.id,
                "tag_name": category.display_name or category.name or ("#%s" % category.id),
                "tag_id_original": category.id,
                "action_taken": action_taken,
                "note": note,
            }
        )

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin()

        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("Please select at least one tag to clean up."))

        category_model = self.env["res.partner.category"]
        has_active = "active" in category_model._fields
        has_child_ids = "child_ids" in category_model._fields

        archived = 0
        unlinked = 0
        skipped = 0
        errors = 0

        for line in selected_lines:
            try:
                with self.env.cr.savepoint():
                    # Server-side recheck: reload the category from DB.
                    category = category_model.with_context(active_test=False).browse(line.category_id.id).exists()
                    if not category:
                        self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
                            {
                                "run_at": fields.Datetime.now(),
                                "user_id": self.env.user.id,
                                "tag_name": line.tag_name,
                                "tag_id_original": line.category_id.id or 0,
                                "action_taken": "skipped",
                                "note": _("Tag no longer exists; nothing to do."),
                            }
                        )
                        skipped += 1
                        continue

                    # Recheck linked partners server-side.
                    partner_count = len(category.partner_ids)
                    if partner_count:
                        self._log_action(
                            category,
                            "skipped",
                            _("Skipped: tag is linked to %s partner(s).") % partner_count,
                        )
                        skipped += 1
                        continue

                    # Safety: do not touch tags that still have children.
                    child_count = len(category.child_ids) if has_child_ids else 0
                    if child_count:
                        self._log_action(
                            category,
                            "skipped",
                            _("Skipped: tag has %s child tag(s). Clean up children first.") % child_count,
                        )
                        skipped += 1
                        continue

                    if has_active:
                        if category.active:
                            category.write({"active": False})
                            self._log_action(category, "archive", _("Archived unused partner tag."))
                            archived += 1
                        else:
                            # Already archived and unused: remove it safely.
                            tag_name = category.display_name or category.name or ("#%s" % category.id)
                            tag_id = category.id
                            category.unlink()
                            self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
                                {
                                    "run_at": fields.Datetime.now(),
                                    "user_id": self.env.user.id,
                                    "tag_name": tag_name,
                                    "tag_id_original": tag_id,
                                    "action_taken": "unlink",
                                    "note": _("Deleted unused archived partner tag."),
                                }
                            )
                            unlinked += 1
                    else:
                        # No active field: unlink only when still unused (rechecked above).
                        tag_name = category.display_name or category.name or ("#%s" % category.id)
                        tag_id = category.id
                        category.unlink()
                        self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
                            {
                                "run_at": fields.Datetime.now(),
                                "user_id": self.env.user.id,
                                "tag_name": tag_name,
                                "tag_id_original": tag_id,
                                "action_taken": "unlink",
                                "note": _("Deleted unused partner tag (no active field available)."),
                            }
                        )
                        unlinked += 1
            except Exception as exc:
                # Savepoint rolled back the failed item; log the error separately.
                self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
                    {
                        "run_at": fields.Datetime.now(),
                        "user_id": self.env.user.id,
                        "tag_name": line.tag_name,
                        "tag_id_original": line.category_id.id or 0,
                        "action_taken": "error",
                        "note": _("Error during cleanup: %s") % str(exc),
                    }
                )
                errors += 1

        # Refresh preview after action.
        self.line_ids.unlink()
        self.write({"line_ids": self._build_preview_commands(), "csv_file": False, "csv_filename": False})

        message = _(
            "Cleanup completed: %(archived)s archived, %(unlinked)s deleted, %(skipped)s skipped, %(errors)s errors.",
            archived=archived,
            unlinked=unlinked,
            skipped=skipped,
            errors=errors,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Partner Tag Cleanup"),
                "message": message,
                "type": "warning" if errors else "success",
                "sticky": True,
                "next": {
                    "type": "ir.actions.act_window",
                    "res_model": self._name,
                    "res_id": self.id,
                    "view_mode": "form",
                    "target": "new",
                },
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Refresh the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Tag ID",
                "Tag Name",
                "Parent",
                "Partner Count",
                "Active State",
                "Suggested Action",
                "Selected",
                "Note",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.category_id.id or "",
                    line.tag_name or "",
                    line.parent_name or "",
                    line.partner_count,
                    line.active_value or "",
                    line.suggested_action or "",
                    "yes" if line.selected else "no",
                    line.note or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_partner_tags_preview_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"csv_file": content, "csv_filename": filename})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _cron_cleanup_stale_partner_tags(self):
        """Cron-safe cleanup: archive/delete unused partner tags.

        The cron is disabled by default. When enabled by an admin, it applies the
        same safe rules as the wizard: server-side recheck for linked partners and
        children before any destructive action.
        """
        category_model = self.env["res.partner.category"].with_context(active_test=False)
        has_active = "active" in category_model._fields
        has_child_ids = "child_ids" in category_model._fields
        categories = category_model.search([("partner_ids", "=", False)], order="id asc")

        for category in categories:
            try:
                with self.env.cr.savepoint():
                    # Server-side recheck.
                    category = category_model.browse(category.id).exists()
                    if not category:
                        continue
                    if category.partner_ids:
                        continue
                    if has_child_ids and category.child_ids:
                        self._log_action(
                            category,
                            "skipped",
                            _("Cron skipped: tag has child tag(s)."),
                        )
                        continue
                    if has_active:
                        if category.active:
                            category.write({"active": False})
                            self._log_action(category, "archive", _("Cron archived unused partner tag."))
                        # Inactive unused tags are left as-is by cron to avoid destructive deletion.
                    else:
                        # No active field available: do not auto-delete in cron to stay safe.
                        self._log_action(
                            category,
                            "skipped",
                            _("Cron skipped: no active field available; manual review required."),
                        )
            except Exception as exc:
                self.env["ninassofts.stale.partner.tag.cleanup.log"].create(
                    {
                        "run_at": fields.Datetime.now(),
                        "user_id": self.env.user.id,
                        "tag_name": category.display_name or category.name or ("#%s" % category.id) if category.exists() else str(category.id),
                        "tag_id_original": category.id,
                        "action_taken": "error",
                        "note": _("Cron error during cleanup: %s") % str(exc),
                    }
                )
        return True


class StalePartnerTagCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.partner.tag.cleanup.wizard.line"
    _description = "Stale Partner Tag Cleanup Wizard Line"
    _order = "tag_name asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.partner.tag.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Select", default=True)
    category_id = fields.Many2one(
        comodel_name="res.partner.category",
        string="Partner Tag",
        required=False,
        readonly=True,
        ondelete="set null",
    )
    tag_name = fields.Char(string="Tag Name", readonly=True)
    partner_count = fields.Integer(string="Linked Partners", readonly=True)
    parent_name = fields.Char(string="Parent Tag", readonly=True)
    active_value = fields.Char(string="Status", readonly=True)
    suggested_action = fields.Selection(
        selection=[
            ("archive", "Archive"),
            ("unlink", "Delete"),
        ],
        string="Suggested Action",
        readonly=True,
    )
    note = fields.Char(string="Note", readonly=True)
