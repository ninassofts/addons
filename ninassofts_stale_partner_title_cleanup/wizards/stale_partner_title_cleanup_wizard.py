import base64
import logging

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)


class StalePartnerTitleCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.partner.title.cleanup.wizard"
    _description = "Stale Partner Title Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.partner.title.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidates", compute="_compute_counts")
    selected_count = fields.Integer(string="Selected", compute="_compute_counts")
    scanned = fields.Boolean(string="Scanned", default=False)
    archivable = fields.Boolean(string="Archive Supported", compute="_compute_archivable")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    result_message = fields.Text(string="Result", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_counts(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    @api.depends()
    def _compute_archivable(self):
        log_model = self.env["ninassofts.stale.partner.title.cleanup.log"]
        for wizard in self:
            wizard.archivable = log_model._is_title_archivable()

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can clean stale partner titles."))
        if "res.partner.title" not in self.env.registry:
            raise UserError(_("The res.partner.title model is not available on this database."))

    def _build_preview_rows(self):
        self.ensure_one()
        log_model = self.env["ninassofts.stale.partner.title.cleanup.log"]
        title_model = self.env["res.partner.title"].sudo()
        titles = title_model.search([])
        if not titles:
            return []
        counts = log_model._count_references_by_title(titles.ids)
        rows = []
        for title in titles:
            linked = counts.get(title.id, 0)
            if linked:
                continue
            rows.append(
                {
                    "title_id": title.id,
                    "title_name": title.display_name or title.name or "",
                    "shortcut": title.shortcut if "shortcut" in title._fields else "",
                    "linked_records": linked,
                    "selected": True,
                    "status": "candidate",
                }
            )
        return rows

    def _return_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale Partner Title Cleanup"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
            "context": dict(self.env.context),
        }

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()
        rows = self._build_preview_rows()
        self.line_ids.unlink()
        self.env["ninassofts.stale.partner.title.cleanup.wizard.line"].create(
            [{**row, "wizard_id": self.id} for row in rows]
        )
        self.write(
            {
                "scanned": True,
                "csv_file": False,
                "csv_filename": False,
                "result_message": _(
                    "Dry-run completed. %s stale partner title(s) found with no linked records."
                )
                % len(rows),
            }
        )
        self.env["ninassofts.stale.partner.title.cleanup.log"].sudo().create(
            {
                "name": _("Stale Partner Title Dry-Run Scan"),
                "user_id": self.env.user.id,
                "action_mode": "scan",
                "candidate_count": len(rows),
                "detail": _("Scan found %s stale title(s).") % len(rows),
            }
        )
        return self._return_action()

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scanned:
            raise UserError(_("Please run the dry-run scan before cleaning."))

        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("Please select at least one stale title to clean."))

        log_model = self.env["ninassofts.stale.partner.title.cleanup.log"]
        title_ids = selected_lines.mapped("title_id").ids
        result = log_model._cleanup_titles(title_ids, action_mode="cleanup")

        # Refresh statuses for display.
        remaining_ids = set(self.env["res.partner.title"].sudo().browse(title_ids).exists().ids)
        archivable = log_model._is_title_archivable()
        for line in selected_lines:
            tid = line.title_id.id
            if tid in remaining_ids:
                if archivable:
                    # If it still exists and is active False, it was archived; if active True, skipped/error.
                    title = self.env["res.partner.title"].sudo().browse(tid)
                    if "active" in title._fields and not title.active:
                        line.status = "archived"
                        line.linked_records = 0
                    else:
                        line.status = "skipped"
                        line.linked_records = log_model._count_references_by_title([tid]).get(tid, 0)
                else:
                    line.status = "skipped"
                    line.linked_records = log_model._count_references_by_title([tid]).get(tid, 0)
            else:
                # Record no longer exists (deleted) or was never loaded; mark deleted.
                line.status = "deleted"
                line.linked_records = 0

        # For lines not selected, keep candidate status.
        message = _(
            "Cleanup completed. Archived: %(archived)s, Deleted: %(deleted)s, Skipped: %(skipped)s, Errors: %(errors)s."
        ) % {
            "archived": result["archived"],
            "deleted": result["deleted"],
            "skipped": result["skipped"],
            "errors": result["errors"],
        }
        self.write(
            {
                "result_message": message + "\n\n" + "\n".join(result.get("lines", [])),
                "csv_file": False,
                "csv_filename": False,
            }
        )
        return self._return_action()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run the dry-run scan first."))

        log_model = self.env["ninassofts.stale.partner.title.cleanup.log"]
        rows = []
        for line in self.line_ids:
            rows.append(
                {
                    "title_id": line.title_id.id or "",
                    "title_name": line.title_name or "",
                    "shortcut": line.shortcut or "",
                    "linked_records": line.linked_records,
                    "selected": "yes" if line.selected else "no",
                    "status": line.status or "candidate",
                }
            )
        content = log_model._build_csv_content(rows)
        filename = "stale_partner_titles_preview.csv"
        self.write(
            {
                "csv_file": base64.b64encode(content.encode("utf-8")),
                "csv_filename": filename,
                "result_message": _("CSV export ready: %s line(s).") % len(rows),
            }
        )
        log_model.sudo().create(
            {
                "name": _("Stale Partner Title CSV Export"),
                "user_id": self.env.user.id,
                "action_mode": "export",
                "candidate_count": len(rows),
                "detail": _("Exported %s preview line(s) to CSV.") % len(rows),
            }
        )
        return self._return_action()


class StalePartnerTitleCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.partner.title.cleanup.wizard.line"
    _description = "Stale Partner Title Cleanup Wizard Line"
    _order = "title_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.partner.title.cleanup.wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    title_id = fields.Many2one(
        "res.partner.title",
        string="Partner Title",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    title_name = fields.Char(string="Title", readonly=True)
    shortcut = fields.Char(string="Abbreviation", readonly=True)
    linked_records = fields.Integer(string="Linked Records", readonly=True)
    selected = fields.Boolean(string="Select", default=True)
    status = fields.Selection(
        [
            ("candidate", "Candidate"),
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Status",
        default="candidate",
        readonly=True,
    )
