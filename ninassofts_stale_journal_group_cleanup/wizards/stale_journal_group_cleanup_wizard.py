import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleJournalGroupCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.journal.group.cleanup.wizard"
    _description = "Stale Journal Group Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.journal.group.cleanup.wizard.line",
        "wizard_id",
        string="Journal Groups",
    )
    stale_count = fields.Integer(string="Stale Groups", compute="_compute_counts")
    total_count = fields.Integer(string="Total Groups", compute="_compute_counts")
    summary = fields.Text(string="Summary", readonly=True)
    include_non_stale = fields.Boolean(
        string="Show Non-Stale Groups",
        help="If enabled, the preview also lists groups that still have linked records.",
    )

    @api.depends("line_ids", "line_ids.is_stale")
    def _compute_counts(self):
        for wizard in self:
            wizard.total_count = len(wizard.line_ids)
            wizard.stale_count = len(wizard.line_ids.filtered("is_stale"))

    def _get_log_model(self):
        return self.env["ninassofts.stale.journal.group.cleanup.log"]

    def _ensure_group_model(self):
        if "account.journal.group" not in self.env:
            raise UserError(
                _("Model account.journal.group is not available. "
                  "Please ensure the Accounting app is installed.")
            )
        return self.env["account.journal.group"]

    def action_scan(self):
        self.ensure_one()
        group_model = self._ensure_group_model()
        groups = group_model.sudo().with_context(active_test=False).search([])
        log_model = self._get_log_model()
        ref_counts = log_model._collect_group_reference_counts(groups.ids)

        lines = []
        for group in groups:
            ref_data = ref_counts.get(group.id, {"count": 0, "details": _("No linked records found.")})
            is_stale = ref_data.get("count", 0) == 0
            if not is_stale and not self.include_non_stale:
                continue
            company = group.company_id if "company_id" in group._fields else False
            has_active = "active" in group._fields
            active_value = bool(group.active) if has_active else True
            lines.append(
                fields.Command.create(
                    {
                        "group_id": group.id,
                        "group_name": group.display_name or group.name or str(group.id),
                        "company_id": company.id if company else False,
                        "references_count": ref_data.get("count", 0),
                        "references_detail": ref_data.get("details", ""),
                        "is_stale": is_stale,
                        "active_value": active_value,
                        "has_active_field": has_active,
                        "selected": is_stale,
                        "recommended_action": self._get_recommended_action(is_stale, has_active),
                    }
                )
            )

        self.line_ids = [fields.Command.clear()] + lines
        stale_count = len([l for l in lines if l[2]["is_stale"]])
        scan_summary = _(
            "Scan completed: %s group(s) scanned, %s stale group(s) displayed."
        ) % (len(groups), stale_count)
        if self.env.context.get("keep_summary") and self.summary:
            self.summary = "%s\n%s" % (self.summary, scan_summary)
        else:
            self.summary = scan_summary
        return self._action_reopen()

    @staticmethod
    def _get_recommended_action(is_stale, has_active):
        if not is_stale:
            return "keep"
        if has_active:
            return "archive"
        return "delete"

    def action_cleanup_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered(lambda l: l.selected and l.is_stale)
        if not selected:
            raise UserError(_("Please select at least one stale journal group to clean."))

        log_model = self._get_log_model()
        group_ids = selected.mapped("group_id")
        summary = log_model._cleanup_groups(group_ids, dry_run=False)
        self.summary = _(
            "Cleanup completed: %s processed, %s archived, %s deleted, %s skipped, %s errors."
        ) % (
            summary.get("processed", 0),
            summary.get("archived", 0),
            summary.get("unlinked", 0),
            summary.get("skipped", 0),
            summary.get("errors", 0),
        )
        # Refresh preview to reflect server-side state.
        return self.with_context(keep_summary=True).action_scan()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview data to export. Run a scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Group ID",
                "Group Name",
                "Company",
                "References Count",
                "References Detail",
                "Is Stale",
                "Active",
                "Has Active Field",
                "Recommended Action",
                "Selected",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.group_id,
                    line.group_name or "",
                    line.company_id.display_name if line.company_id else "",
                    line.references_count,
                    line.references_detail or "",
                    "yes" if line.is_stale else "no",
                    "yes" if line.active_value else "no",
                    "yes" if line.has_active_field else "no",
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_journal_groups_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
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

    def _action_reopen(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": _("Stale Journal Group Cleanup"),
        }


class StaleJournalGroupCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.journal.group.cleanup.wizard.line"
    _description = "Stale Journal Group Cleanup Wizard Line"
    _order = "is_stale desc, group_name, id"

    wizard_id = fields.Many2one(
        "ninassofts.stale.journal.group.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    group_id = fields.Integer(string="Group ID", required=True, index=True)
    group_name = fields.Char(string="Journal Group")
    company_id = fields.Many2one("res.company", string="Company")
    references_count = fields.Integer(string="References")
    references_detail = fields.Text(string="Reference Details")
    is_stale = fields.Boolean(string="Stale")
    active_value = fields.Boolean(string="Active")
    has_active_field = fields.Boolean(string="Has Active Field")
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("delete", "Delete"),
            ("keep", "Keep"),
        ],
        string="Recommended Action",
    )
    selected = fields.Boolean(string="Select")
