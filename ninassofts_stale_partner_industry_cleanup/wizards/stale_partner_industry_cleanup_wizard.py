import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StalePartnerIndustryCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.partner.industry.cleanup.wizard"
    _description = "Stale Partner Industry Cleanup Wizard"

    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.partner.industry.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Unused Industries",
    )
    scanned = fields.Boolean(string="Scanned", default=False)
    total_candidates = fields.Integer(
        string="Candidates",
        compute="_compute_total_candidates",
    )

    @api.depends("line_ids")
    def _compute_total_candidates(self):
        for wizard in self:
            wizard.total_candidates = len(wizard.line_ids)

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only administrators can run the stale partner industry cleanup."))

    def _get_log_model(self):
        return self.env["ninassofts.stale.partner.industry.cleanup.log"]

    def action_scan(self):
        self.ensure_one()
        self._check_admin_access()
        log_model = self._get_log_model()

        # Defensive: active_test=True by default; we target active clutter.
        industries = self.env["res.partner.industry"].search([])
        counts = log_model._count_links_for_industries(industries.ids)

        lines_commands = [(5, 0, 0)]
        archivable = "active" in self.env["res.partner.industry"]._fields
        for industry in industries:
            linked_count = counts.get(industry.id, 0)
            if linked_count != 0:
                continue
            lines_commands.append(
                (
                    0,
                    0,
                    {
                        "industry_id": industry.id,
                        "industry_name": industry.display_name or industry.name,
                        "linked_count": linked_count,
                        "recommended_action": "archive" if archivable else "delete",
                        "selected": True,
                    },
                )
            )

        self.write({"line_ids": lines_commands, "scanned": True})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _selected_lines(self):
        self.ensure_one()
        lines = self.line_ids.filtered(lambda line: line.selected and line.industry_id)
        if not lines:
            raise UserError(_("Please select at least one unused industry to clean."))
        return lines

    def action_cleanup_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scanned:
            raise UserError(_("Please scan for unused industries before cleaning."))

        selected_lines = self._selected_lines()
        # Snapshot data before cleanup: deleting an industry may cascade-delete the
        # transient line (industry_id has ondelete='cascade').
        line_snapshots = [
            {
                "industry_id": line.industry_id.id,
                "industry_name": line.industry_name or "",
            }
            for line in selected_lines
        ]

        log_model = self._get_log_model()
        logs = self.env["ninassofts.stale.partner.industry.cleanup.log"]
        industry_model = self.env["res.partner.industry"].with_context(active_test=False)
        for snap in line_snapshots:
            industry = industry_model.browse(snap["industry_id"]).exists()
            if not industry:
                logs |= log_model._log_action(
                    industry_name=snap["industry_name"] or _("(missing)"),
                    industry_original_id=snap["industry_id"],
                    action="skipped",
                    linked_count=0,
                    details=_("Industry no longer exists."),
                )
                continue
            action, linked_count, details, name, industry_id = log_model._cleanup_industry(industry)
            logs |= log_model._log_action(
                industry_name=name,
                industry_original_id=industry_id,
                action=action,
                linked_count=linked_count,
                details=details,
            )

        # Refresh the wizard to reflect remaining candidates.
        self.action_scan()
        return {
            "type": "ir.actions.act_window",
            "name": _("Cleanup Log"),
            "res_model": "ninassofts.stale.partner.industry.cleanup.log",
            "view_mode": "list,form",
            "domain": [("id", "in", logs.ids)],
            "target": "current",
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.scanned:
            raise UserError(_("Please scan for unused industries before exporting."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Industry ID", "Industry Name", "Linked Records", "Recommended Action", "Selected"])
        for line in self.line_ids:
            writer.writerow(
                [
                    line.industry_id.id or "",
                    line.industry_name or "",
                    line.linked_count,
                    line.recommended_action or "",
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_partner_industries_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": content,
                "mimetype": "text/csv",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    @api.model
    def _run_cleanup(self, industry_ids=None, cron_mode=False):
        """Reusable cleanup entry point.

        When industry_ids is None, scans all active industries and cleans unused ones.
        Returns created log records.
        """
        log_model = self._get_log_model()
        domain = []
        if industry_ids:
            domain = [("id", "in", industry_ids)]
        industries = self.env["res.partner.industry"].search(domain)
        counts = log_model._count_links_for_industries(industries.ids)
        logs = self.env["ninassofts.stale.partner.industry.cleanup.log"]
        for industry in industries:
            if counts.get(industry.id, 0) != 0:
                continue
            action, linked_count, details, name, industry_id = log_model._cleanup_industry(industry)
            logs |= log_model._log_action(
                industry_name=name,
                industry_original_id=industry_id,
                action=action,
                linked_count=linked_count,
                details=details,
            )
        return logs


class StalePartnerIndustryCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.partner.industry.cleanup.wizard.line"
    _description = "Stale Partner Industry Cleanup Wizard Line"
    _order = "industry_name, id"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.partner.industry.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    industry_id = fields.Many2one(
        comodel_name="res.partner.industry",
        string="Industry",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    industry_name = fields.Char(string="Industry Name", readonly=True)
    linked_count = fields.Integer(string="Linked Records", readonly=True)
    recommended_action = fields.Selection(
        selection=[
            ("archive", "Archive"),
            ("delete", "Delete"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    selected = fields.Boolean(string="Select", default=True)
