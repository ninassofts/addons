# -*- coding: utf-8 -*-
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StalePaymentTermCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.payment.term.cleanup.wizard"
    _description = "Stale Payment Term Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Inactive Since (Days)",
        required=True,
        default=365,
        help=(
            "Payment terms whose last posted invoice/refund using them is older than this "
            "number of days are considered stale. If 'Include Never Used' is enabled, "
            "active terms with no posted invoice/refund are also included."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Limit the preview to payment terms belonging to this company. "
        "Leave empty to scan all companies.",
    )
    include_shared_terms = fields.Boolean(
        string="Include Shared Terms (No Company)",
        default=False,
        help=(
            "When a company filter is set, also include payment terms with no company. "
            "Disabled by default to avoid archiving shared terms by accident."
        ),
    )
    include_never_used = fields.Boolean(
        string="Include Never Used Terms",
        default=True,
        help="Include active payment terms that have never been used on a posted invoice/refund.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.payment.term.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(string="Preview Count", compute="_compute_preview_count")
    state = fields.Selection(
        selection=[("draft", "Draft"), ("preview", "Preview")],
        default="draft",
        required=True,
    )

    @api.depends("line_ids")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))
            if wizard.threshold_days > 36500:
                raise UserError(_("The threshold is too large. Please use a value up to 36500 days."))

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators can run stale payment term cleanup."))

    def _get_cutoff_date(self):
        self.ensure_one()
        return fields.Date.subtract(fields.Date.context_today(self), days=self.threshold_days)

    def _get_term_domain(self):
        self.ensure_one()
        domain = [("active", "=", True)]
        if self.company_id:
            if self.include_shared_terms:
                domain = [*domain, "|", ("company_id", "=", self.company_id.id), ("company_id", "=", False)]
            else:
                domain.append(("company_id", "=", self.company_id.id))
        return domain

    def _get_move_term_field(self):
        Move = self.env["account.move"]
        # TODO(20.0): confirm account.move field name for payment term in Odoo 20 source.
        # 18.0 uses invoice_payment_term_id; defensive fallback kept for safety.
        if "invoice_payment_term_id" in Move._fields:
            return "invoice_payment_term_id"
        # Defensive fallback for legacy/custom naming.
        if "payment_term_id" in Move._fields:
            return "payment_term_id"
        return False

    def _get_last_posted_invoice_date(self, term):
        """Return the most recent posted invoice/refund date using this payment term, or False."""
        self.ensure_one()
        term_field = self._get_move_term_field()
        if not term_field:
            return False
        domain = [
            (term_field, "=", term.id),
            ("state", "=", "posted"),
            ("move_type", "in", ("out_invoice", "out_refund", "in_invoice", "in_refund")),
        ]
        move = self.env["account.move"].search(
            domain, order="invoice_date desc, date desc, id desc", limit=1
        )
        if not move:
            return False
        return move.invoice_date or move.date or False

    def _is_term_stale(self, term):
        """Return (is_stale, last_used_date, reason)."""
        self.ensure_one()
        last_used = self._get_last_posted_invoice_date(term)
        cutoff = self._get_cutoff_date()
        if not last_used:
            if self.include_never_used:
                return True, False, _("Never used on a posted invoice/refund")
            return False, False, _("Never used (excluded by filter)")
        if last_used < cutoff:
            return True, last_used, _("Last posted use is older than the threshold")
        return False, last_used, _("Recently used on a posted invoice/refund")

    def _build_preview_lines(self):
        self.ensure_one()
        terms = self.env["account.payment.term"].search(self._get_term_domain(), order="name asc, id asc")
        lines = []
        for term in terms:
            is_stale, last_used, reason = self._is_term_stale(term)
            if not is_stale:
                continue
            lines.append(
                {
                    "term_id": term.id,
                    "term_name": term.name,
                    "company_id": term.company_id.id if term.company_id else False,
                    "last_used_date": last_used,
                    "reason": reason,
                    "selected": True,
                }
            )
        return terms, lines

    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()
        _all_candidates, line_vals = self._build_preview_lines()
        self.line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in line_vals]
        self.state = "preview"
        self._create_log(
            action_type="preview",
            terms_found=len(line_vals),
            terms_archived=0,
            detail=self._preview_detail(line_vals),
        )
        return self._action_reload()

    def _preview_detail(self, line_vals):
        self.ensure_one()
        cutoff = self._get_cutoff_date()
        header = [
            "Dry-run preview (no archive performed).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(cutoff),
            "Company filter: %s" % (self.company_id.display_name if self.company_id else "All companies"),
            "Include shared terms: %s" % ("Yes" if self.include_shared_terms else "No"),
            "Include never used terms: %s" % ("Yes" if self.include_never_used else "No"),
            "Candidates found: %s" % len(line_vals),
        ]
        for vals in line_vals[:100]:
            header.append(
                "- [%s] %s (company_id=%s, last_used=%s)"
                % (
                    vals["term_id"],
                    vals["term_name"],
                    vals["company_id"] or "shared",
                    fields.Date.to_string(vals["last_used_date"]) if vals["last_used_date"] else "never",
                )
            )
        if len(line_vals) > 100:
            header.append("... (%s more)" % (len(line_vals) - 100))
        return "\n".join(header)

    def _recheck_term_is_safe(self, term):
        """Server-side recheck before archiving. Returns (safe_bool, reason)."""
        self.ensure_one()
        if not term.exists():
            return False, _("Payment term no longer exists.")
        if not term.active:
            return False, _("Payment term is already archived.")
        # Company scope recheck
        if self.company_id:
            if self.include_shared_terms:
                if term.company_id and term.company_id != self.company_id:
                    return False, _("Payment term company is outside the selected scope.")
            else:
                if term.company_id != self.company_id:
                    return False, _("Payment term company is outside the selected scope.")
        # Usage/staleness recheck
        is_stale, last_used, reason = self._is_term_stale(term)
        if not is_stale:
            if last_used:
                return False, _("Payment term was used recently on a posted invoice/refund (last used: %s).") % fields.Date.to_string(last_used)
            return False, _("Payment term is not eligible (never-used filter disabled or state changed).")
        return True, reason

    def action_archive_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines found. Run Preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.term_id)
        if not selected_lines:
            raise UserError(_("No payment terms selected for archive."))

        archived = self.env["account.payment.term"].browse()
        skipped_details = []
        for line in selected_lines:
            term = line.term_id
            safe, reason = self._recheck_term_is_safe(term)
            if not safe:
                skipped_details.append("[%s] %s: %s" % (term.id, term.display_name, reason))
                continue
            # Final conservative write: archive only the active flag.
            term.write({"active": False})
            archived |= term

        detail = [
            "Archive action completed (server-side recheck applied).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(self._get_cutoff_date()),
            "Company filter: %s" % (self.company_id.display_name if self.company_id else "All companies"),
            "Include shared terms: %s" % ("Yes" if self.include_shared_terms else "No"),
            "Include never used terms: %s" % ("Yes" if self.include_never_used else "No"),
            "Selected: %s" % len(selected_lines),
            "Archived: %s" % len(archived),
            "Skipped: %s" % len(skipped_details),
        ]
        if archived:
            detail.append("Archived payment terms:")
            for term in archived:
                detail.append("- [%s] %s" % (term.id, term.display_name))
        if skipped_details:
            detail.append("Skipped payment terms:")
            detail.extend("- %s" % msg for msg in skipped_details)

        self._create_log(
            action_type="archive",
            terms_found=len(self.line_ids),
            terms_archived=len(archived),
            detail="\n".join(detail),
        )

        # Refresh preview lines to reflect actual state.
        remaining = self.line_ids.filtered(lambda l: l.term_id.active)
        removed = self.line_ids - remaining
        if removed:
            removed.unlink()
        for line in remaining:
            safe, reason = self._recheck_term_is_safe(line.term_id)
            line.selected = bool(safe)
            line.reason = reason

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale payment term cleanup"),
                "message": _(
                    "Archived %(archived)s payment term(s). Skipped %(skipped)s term(s).",
                    archived=len(archived),
                    skipped=len(skipped_details),
                ),
                "type": "warning" if skipped_details else "success",
                "sticky": bool(skipped_details),
                "next": self._action_reload(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "Payment Term ID",
            "Payment Term Name",
            "Company",
            "Last Posted Invoice/Refund Date",
            "Selected",
            "Reason",
        ])
        for line in self.line_ids:
            writer.writerow([
                line.term_id.id if line.term_id else "",
                line.term_name or "",
                line.company_id.display_name if line.company_id else "",
                fields.Date.to_string(line.last_used_date) if line.last_used_date else "",
                "yes" if line.selected else "no",
                line.reason or "",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_payment_terms_preview_%s.csv" % fields.Date.to_string(fields.Date.context_today(self))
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

    def _create_log(self, action_type, terms_found, terms_archived, detail):
        self.ensure_one()
        self.env["ninassofts.stale.payment.term.cleanup.log"].create(
            {
                "name": "Stale Payment Term Cleanup",
                "action_type": action_type,
                "threshold_days": self.threshold_days,
                "company_id": self.company_id.id if self.company_id else False,
                "include_never_used": self.include_never_used,
                "include_shared_terms": self.include_shared_terms,
                "terms_found": terms_found,
                "terms_archived": terms_archived,
                "detail": detail,
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }


class StalePaymentTermCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.payment.term.cleanup.wizard.line"
    _description = "Stale Payment Term Cleanup Wizard Line"
    _order = "last_used_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.payment.term.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    term_id = fields.Many2one(
        "account.payment.term",
        string="Payment Term",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    term_name = fields.Char(string="Payment Term Name", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
    )
    last_used_date = fields.Date(string="Last Posted Use", readonly=True)
    reason = fields.Char(string="Reason / Status", readonly=True)
    selected = fields.Boolean(string="Archive", default=True)
