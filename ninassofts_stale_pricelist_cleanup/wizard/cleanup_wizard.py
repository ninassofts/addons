import base64
import csv
import io
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StalePricelistCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.pricelist.cleanup.wizard"
    _description = "Stale Pricelist Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Older Than (Days)",
        required=True,
        default=180,
        help=(
            "Pricelists with no confirmed sale order using them since this many days "
            "are considered stale."
        ),
    )
    include_never_used = fields.Boolean(
        string="Include Never Used",
        default=True,
        help=(
            "When enabled, active pricelists that were never used on any confirmed "
            "sale order are also included as stale candidates."
        ),
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        help="Optional filter. Leave empty to scan all currencies.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        help=(
            "Scope filter. The scan includes pricelists belonging to this company "
            "or shared pricelists (no company). Usage checks consider confirmed "
            "sale orders across all companies to avoid archiving a shared pricelist "
            "still in use elsewhere."
        ),
    )
    line_ids = fields.One2many(
        "ninassofts.stale.pricelist.cleanup.wizard.line",
        "wizard_id",
        string="Candidates",
    )
    candidate_count = fields.Integer(string="Candidate Count", compute="_compute_candidate_count")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    log_id = fields.Many2one(
        "ninassofts.stale.pricelist.cleanup.log",
        string="Audit Log",
        readonly=True,
    )

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators can run the stale pricelist cleanup."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.now() - timedelta(days=self.threshold_days)

    def _get_pricelist_domain(self):
        self.ensure_one()
        domain = [("active", "=", True)]
        if self.company_id:
            domain.append(("company_id", "in", [self.company_id.id, False]))
        if self.currency_id:
            domain.append(("currency_id", "=", self.currency_id.id))
        return domain

    def _get_last_confirmed_order_dates(self, pricelists):
        """Return a map {pricelist_id: last_confirmed_date_order}.

        Confirmed sale orders in Odoo 18 use state 'sale' (locked orders remain
        in 'sale' with locked=True). We check across all companies to avoid
        archiving a shared pricelist that is still used elsewhere.

        TODO(20.0): Validate on Odoo 20 source that confirmed/locked sale orders
        are still represented by state='sale' and that date_order is the right
        field/aggregate for "last confirmed order". Adjust domain if 20.0
        introduces a distinct locked state or renames fields.
        """
        if not pricelists:
            return {}
        domain = [
            ("pricelist_id", "in", pricelists.ids),
            ("state", "=", "sale"),
        ]
        # TODO(20.0): Confirm _read_group signature/behavior on Odoo 20 (groupby
        # list + aggregates list) against the target source.
        groups = self.env["sale.order"]._read_group(
            domain,
            groupby=["pricelist_id"],
            aggregates=["date_order:max"],
        )
        result = {}
        for pricelist, max_date in groups:
            if pricelist:
                result[pricelist.id] = max_date
        return result

    def _is_stale_pricelist(self, pricelist, cutoff, last_confirmed_dates):
        self.ensure_one()
        last_date = last_confirmed_dates.get(pricelist.id)
        if not last_date:
            return self.include_never_used
        return last_date < cutoff

    def _find_stale_pricelists(self):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        pricelists = self.env["product.pricelist"].search(self._get_pricelist_domain())
        last_confirmed_dates = self._get_last_confirmed_order_dates(pricelists)
        stale = pricelists.filtered(
            lambda pl: self._is_stale_pricelist(pl, cutoff, last_confirmed_dates)
        )
        return stale, cutoff, last_confirmed_dates

    def _get_reason(self, pricelist, last_confirmed_dates):
        self.ensure_one()
        last_date = last_confirmed_dates.get(pricelist.id)
        if not last_date:
            return _("Never used on a confirmed sale order")
        return _("Last confirmed sale order: %s (older than %s days)") % (
            fields.Datetime.to_string(last_date),
            self.threshold_days,
        )

    def _prepare_line_vals(self, pricelist, last_confirmed_dates):
        return {
            "selected": True,
            "pricelist_id": pricelist.id,
            "currency_id": pricelist.currency_id.id,
            "pricelist_company_id": pricelist.company_id.id,
            "last_confirmed_order_date": last_confirmed_dates.get(pricelist.id),
            "reason": self._get_reason(pricelist, last_confirmed_dates),
        }

    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()
        stale_pricelists, cutoff, last_confirmed_dates = self._find_stale_pricelists()
        self.line_ids = [(5, 0, 0)]
        lines_vals = [
            self._prepare_line_vals(pricelist, last_confirmed_dates)
            for pricelist in stale_pricelists
        ]
        if lines_vals:
            self.line_ids = [(0, 0, vals) for vals in lines_vals]
        log = self._create_log(
            stale_pricelists=stale_pricelists,
            archived_pricelists=self.env["product.pricelist"],
            last_confirmed_dates=last_confirmed_dates,
            action="preview",
            note=_("Dry-run preview generated. %s candidate(s) found (cutoff: %s).")
            % (len(stale_pricelists), fields.Datetime.to_string(cutoff)),
        )
        self.log_id = log.id
        return self._reload_action()

    def _prepare_log_line_vals(self, pricelist, last_confirmed_dates, action_taken, message):
        return {
            "pricelist_id": pricelist.id,
            "pricelist_display": pricelist.display_name,
            "currency_id": pricelist.currency_id.id,
            "pricelist_company_id": pricelist.company_id.id,
            "last_confirmed_order_date": last_confirmed_dates.get(pricelist.id),
            "action_taken": action_taken,
            "message": message,
        }

    def _create_log(self, stale_pricelists, archived_pricelists, last_confirmed_dates, action, note):
        self.ensure_one()
        line_commands = []
        archived_ids = set(archived_pricelists.ids)
        logged_ids = set()
        for pricelist in stale_pricelists:
            logged_ids.add(pricelist.id)
            if pricelist.id in archived_ids:
                action_taken = "archived"
                message = _("Archived by cleanup wizard.")
            elif action == "archive":
                action_taken = "skipped"
                message = _("Not selected for archiving.")
            else:
                action_taken = "candidate"
                message = _("Preview only; no change applied.")
            line_commands.append(
                (
                    0,
                    0,
                    self._prepare_log_line_vals(
                        pricelist, last_confirmed_dates, action_taken, message
                    ),
                )
            )
        # Include selected lines that were skipped during server-side recheck.
        if action == "archive":
            selected_not_stale = self.line_ids.filtered(
                lambda l: l.selected and l.pricelist_id and l.pricelist_id.id not in logged_ids
            )
            for line in selected_not_stale:
                pricelist = line.pricelist_id.exists()
                if not pricelist:
                    continue
                line_commands.append(
                    (
                        0,
                        0,
                        self._prepare_log_line_vals(
                            pricelist,
                            last_confirmed_dates,
                            "skipped",
                            _("Skipped during server-side recheck (no longer stale/active or outside filters)."),
                        ),
                    )
                )
        log = self.env["ninassofts.stale.pricelist.cleanup.log"].create(
            {
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "threshold_days": self.threshold_days,
                "include_never_used": self.include_never_used,
                "currency_id": self.currency_id.id or False,
                "company_id": self.company_id.id,
                "candidate_count": len(stale_pricelists),
                "archived_count": len(archived_pricelists),
                "note": note,
                "line_ids": line_commands,
            }
        )
        return log

    def action_archive_selected(self):
        self.ensure_one()
        self._check_admin_access()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.pricelist_id)
        if not selected_lines:
            raise UserError(_("Please select at least one pricelist to archive."))

        stale_pricelists, cutoff, last_confirmed_dates = self._find_stale_pricelists()
        stale_ids = set(stale_pricelists.ids)
        to_archive = self.env["product.pricelist"]
        skipped_not_stale = self.env["product.pricelist"]
        for line in selected_lines:
            pricelist = line.pricelist_id.exists()
            if not pricelist:
                continue
            # Server-side recheck: still active and still stale under current filters.
            if pricelist.id in stale_ids and pricelist.active:
                to_archive |= pricelist
            else:
                skipped_not_stale |= pricelist

        if to_archive:
            # Archive only the server-side validated set.
            to_archive.action_archive()

        log = self._create_log(
            stale_pricelists=stale_pricelists,
            archived_pricelists=to_archive,
            last_confirmed_dates=last_confirmed_dates,
            action="archive",
            note=_(
                "Archive executed. Selected: %s, archived: %s, skipped by recheck: %s (cutoff: %s)."
            )
            % (
                len(selected_lines),
                len(to_archive),
                len(skipped_not_stale),
                fields.Datetime.to_string(cutoff),
            ),
        )
        self.log_id = log.id

        # Refresh preview lines to reflect current state.
        remaining = stale_pricelists.filtered(lambda pl: pl.active)
        self.line_ids = [(5, 0, 0)]
        if remaining:
            self.line_ids = [
                (0, 0, self._prepare_line_vals(pricelist, last_confirmed_dates))
                for pricelist in remaining
            ]

        message = _("%s pricelist(s) archived, %s skipped by server-side recheck.") % (
            len(to_archive),
            len(skipped_not_stale),
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Pricelist Cleanup"),
                "message": message,
                "type": "success" if to_archive else "warning",
                "sticky": False,
                "next": self._reload_action(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no candidate line to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Pricelist ID",
                "Pricelist",
                "Currency",
                "Company",
                "Last Confirmed Order",
                "Selected",
                "Reason",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.pricelist_id.id or "",
                    line.pricelist_id.display_name or "",
                    line.currency_id.display_name or "",
                    line.pricelist_company_id.display_name or "",
                    fields.Datetime.to_string(line.last_confirmed_order_date)
                    if line.last_confirmed_order_date
                    else "",
                    "yes" if line.selected else "no",
                    line.reason or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_pricelists_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write({"csv_file": content, "csv_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def _reload_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": _("Stale Pricelist Cleanup"),
        }

    @api.model
    def _cron_cleanup_stale_pricelists(self, threshold_days=180, include_never_used=True):
        """Optional cron (disabled by default). Archives stale pricelists using safe defaults."""
        if not self.env.user.has_group("base.group_system"):
            return False
        wizard = self.create(
            {
                "threshold_days": threshold_days,
                "include_never_used": include_never_used,
                "company_id": self.env.company.id,
            }
        )
        stale_pricelists, cutoff, last_confirmed_dates = wizard._find_stale_pricelists()
        if not stale_pricelists:
            wizard._create_log(
                stale_pricelists=stale_pricelists,
                archived_pricelists=self.env["product.pricelist"],
                last_confirmed_dates=last_confirmed_dates,
                action="archive",
                note=_("Cron executed: no stale pricelist found (cutoff: %s).")
                % fields.Datetime.to_string(cutoff),
            )
            return True
        stale_pricelists.action_archive()
        wizard._create_log(
            stale_pricelists=stale_pricelists,
            archived_pricelists=stale_pricelists,
            last_confirmed_dates=last_confirmed_dates,
            action="archive",
            note=_("Cron executed: archived %s stale pricelist(s) (cutoff: %s).")
            % (len(stale_pricelists), fields.Datetime.to_string(cutoff)),
        )
        return True


class StalePricelistCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.pricelist.cleanup.wizard.line"
    _description = "Stale Pricelist Cleanup Wizard Line"
    _order = "last_confirmed_order_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.pricelist.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Select", default=True)
    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Pricelist",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        readonly=True,
    )
    pricelist_company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
    )
    last_confirmed_order_date = fields.Datetime(
        string="Last Confirmed Order",
        readonly=True,
    )
    reason = fields.Char(string="Reason", readonly=True)
