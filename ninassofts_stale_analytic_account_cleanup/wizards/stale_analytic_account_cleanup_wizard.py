import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleAnalyticAccountCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.analytic.account.cleanup.wizard"
    _description = "Stale Analytic Account Cleanup Wizard"

    @api.model
    def _cron_archive_stale_analytic_accounts(self):
        """Cron entry point (disabled by default).

        Runs with safe defaults: 365 days, include never-used accounts, current company.
        Archives only accounts that pass the server-side recheck.
        """
        wizard = self.create(
            {
                "threshold_days": 365,
                "include_never_used": True,
                "company_id": self.env.company.id,
            }
        )
        wizard.action_preview()
        if wizard.line_ids:
            wizard.action_archive_selected()

    threshold_days = fields.Integer(
        string="Inactive Since (Days)",
        default=365,
        required=True,
        help="Analytic accounts with no analytic line at or after the cutoff date are considered stale.",
    )
    include_never_used = fields.Boolean(
        string="Include Never Used",
        default=True,
        help="Include active analytic accounts that have no analytic lines at all.",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Limit the scan to this company. Accounts shared across companies (no company) are included.",
    )
    plan_id = fields.Many2one(
        comodel_name="account.analytic.plan",
        string="Analytic Plan",
        help="Optional filter. Applied only when analytic accounts have a plan field.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.analytic.account.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidates", compute="_compute_candidate_count")
    has_plan_field = fields.Boolean(string="Plan Field Available", compute="_compute_has_plan_field")

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.depends()
    def _compute_has_plan_field(self):
        has_plan = "plan_id" in self.env["account.analytic.account"]._fields
        for wizard in self:
            wizard.has_plan_field = has_plan

    def _get_cutoff_date(self):
        self.ensure_one()
        if self.threshold_days < 0:
            raise UserError(_("The threshold must be zero or a positive number of days."))
        return fields.Date.subtract(fields.Date.context_today(self), days=self.threshold_days)

    def _get_account_domain(self):
        self.ensure_one()
        account_model = self.env["account.analytic.account"]
        domain = [("active", "=", True)]
        if self.company_id and "company_id" in account_model._fields:
            domain.append(("company_id", "in", [self.company_id.id, False]))
        if self.plan_id and "plan_id" in account_model._fields:
            domain.append(("plan_id", "=", self.plan_id.id))
        return domain

    def _get_last_activity_map(self, account_ids):
        """Return {account_id: last_date} for accounts that have analytic lines.

        Uses analytic lines only, as required. Batched read_group for performance.
        """
        if not account_ids:
            return {}
        line_model = self.env["account.analytic.line"]
        domain = [("account_id", "in", list(account_ids))]
        if self.company_id and "company_id" in line_model._fields:
            domain.append(("company_id", "in", [self.company_id.id, False]))

        # Odoo 18: _read_group returns list of tuples grouped by groupby fields.
        groups = line_model._read_group(
            domain=domain,
            groupby=["account_id"],
            aggregates=["date:max"],
        )
        result = {}
        for account, max_date in groups:
            if account:
                result[account.id] = max_date
        return result

    def _find_candidates(self):
        self.ensure_one()
        cutoff = self._get_cutoff_date()
        account_model = self.env["account.analytic.account"]
        domain = self._get_account_domain()
        accounts = account_model.search(domain)
        if not accounts:
            return [], cutoff

        last_activity = self._get_last_activity_map(set(accounts.ids))
        candidates = []
        for account in accounts:
            last_date = last_activity.get(account.id)
            if last_date:
                if last_date >= cutoff:
                    continue
                reason = "stale"
            else:
                if not self.include_never_used:
                    continue
                reason = "never_used"
            candidates.append((account, last_date, reason))
        return candidates, cutoff

    def action_preview(self):
        self.ensure_one()
        candidates, cutoff = self._find_candidates()
        self.line_ids = [(5, 0, 0)]
        lines_vals = []
        for account, last_date, reason in candidates:
            vals = {
                "wizard_id": self.id,
                "account_id": account.id,
                "last_activity_date": last_date,
                "reason": reason,
                "selected": True,
            }
            # Defensive: only set company/plan if present on account.
            if "company_id" in account._fields:
                vals["company_id"] = account.company_id.id
            if "plan_id" in account._fields:
                vals["plan_id"] = account.plan_id.id
            lines_vals.append((0, 0, vals))
        self.line_ids = lines_vals
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context, preview_cutoff=str(cutoff)),
        }

    def _recheck_account_is_still_stale(self, account, cutoff):
        """Server-side recheck before archive: account must be active and have no recent line."""
        self.ensure_one()
        if not account.exists() or not account.active:
            return False, _("Account no longer exists or is already archived.")
        line_model = self.env["account.analytic.line"]
        domain = [("account_id", "=", account.id)]
        if self.company_id and "company_id" in line_model._fields:
            domain.append(("company_id", "in", [self.company_id.id, False]))
        # Any line at/after cutoff blocks archiving.
        recent = line_model.search_count(domain + [("date", ">=", cutoff)], limit=1)
        if recent:
            return False, _("Recent analytic activity found on or after cutoff.")
        # If never-used was not allowed, block accounts that still have no line only when option enabled.
        has_any = line_model.search_count(domain, limit=1)
        if not has_any and not self.include_never_used:
            return False, _("Never-used accounts are excluded by the current filter.")
        if has_any:
            # stale case: ensure no recent line (already checked) - ok
            return True, ""
        # never used case
        return True, ""

    def action_archive_selected(self):
        self.ensure_one()
        selected = self.line_ids.filtered("selected")
        if not selected:
            raise UserError(_("Please select at least one analytic account to archive."))

        cutoff = self._get_cutoff_date()
        archived = self.env["account.analytic.account"].browse()
        skipped_details = []
        for line in selected:
            account = line.account_id
            ok, reason = self._recheck_account_is_still_stale(account, cutoff)
            if not ok:
                skipped_details.append(
                    _("- %s (ID %s): %s") % (account.display_name or line.account_id.id, account.id or line.account_id.id, reason)
                )
                continue
            # Archive is reversible (active=False). Server-side recheck done above.
            account.write({"active": False})
            archived |= account

        detail_lines = []
        if archived:
            detail_lines.append(_("Archived accounts:"))
            for account in archived:
                detail_lines.append(_("- %s (ID %s)") % (account.display_name, account.id))
        if skipped_details:
            detail_lines.append(_("Skipped accounts:"))
            detail_lines.extend(skipped_details)
        if not detail_lines:
            detail_lines.append(_("No account was archived."))

        self.env["ninassofts.stale.analytic.account.cleanup.log"].create(
            {
                "run_date": fields.Datetime.now(),
                "user_id": self.env.user.id,
                "company_id": self.company_id.id if self.company_id else False,
                "threshold_days": self.threshold_days,
                "include_never_used": self.include_never_used,
                "total_candidates": len(self.line_ids),
                "archived_count": len(archived),
                "skipped_count": len(selected) - len(archived),
                "detail": "\n".join(detail_lines),
            }
        )

        # Refresh preview to reflect current state (server-side recheck already done).
        next_action = self.action_preview()
        message = _("%s account(s) archived, %s skipped.") % (len(archived), len(selected) - len(archived))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Analytic Account Cleanup"),
                "message": message,
                "type": "warning" if (len(selected) - len(archived)) else "success",
                "sticky": False,
                "next": next_action,
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview line to export. Run the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Account ID",
            "Account Name",
            "Company",
            "Analytic Plan",
            "Last Activity Date",
            "Reason",
            "Selected",
        ])
        reason_labels = {
            "never_used": _("Never Used"),
            "stale": _("No Recent Activity"),
        }
        for line in self.line_ids:
            writer.writerow([
                line.account_id.id or "",
                line.account_display_name or "",
                line.company_id.display_name or "",
                line.plan_id.display_name or "",
                line.last_activity_date or "",
                reason_labels.get(line.reason, line.reason or ""),
                _("Yes") if line.selected else _("No"),
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_analytic_accounts_preview.csv"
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


class StaleAnalyticAccountCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.analytic.account.cleanup.wizard.line"
    _description = "Stale Analytic Account Cleanup Wizard Line"
    _order = "last_activity_date asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.analytic.account.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    account_id = fields.Many2one(
        comodel_name="account.analytic.account",
        string="Analytic Account",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    account_display_name = fields.Char(
        related="account_id.display_name",
        string="Account Name",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
        ondelete="restrict",
    )
    plan_id = fields.Many2one(
        comodel_name="account.analytic.plan",
        string="Analytic Plan",
        readonly=True,
        ondelete="restrict",
    )
    last_activity_date = fields.Date(string="Last Activity", readonly=True)
    reason = fields.Selection(
        selection=[
            ("never_used", "Never Used"),
            ("stale", "No Recent Activity"),
        ],
        string="Reason",
        readonly=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
