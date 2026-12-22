# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StalePaymentTermCleanupLog(models.Model):
    _name = "ninassofts.stale.payment.term.cleanup.log"
    _description = "Stale Payment Term Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default="Stale Payment Term Cleanup",
        readonly=True,
    )
    action_type = fields.Selection(
        selection=[
            ("preview", "Preview"),
            ("archive", "Archive"),
            ("cron_preview", "Cron Preview"),
        ],
        string="Action Type",
        required=True,
        readonly=True,
        index=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company Filter",
        readonly=True,
        ondelete="set null",
    )
    include_never_used = fields.Boolean(string="Include Never Used", readonly=True)
    include_shared_terms = fields.Boolean(string="Include Shared Terms", readonly=True)
    terms_found = fields.Integer(string="Terms Found", readonly=True)
    terms_archived = fields.Integer(string="Terms Archived", readonly=True)
    detail = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Executed By",
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="set null",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        readonly=True,
        default=fields.Datetime.now,
    )

    @api.depends("name", "action_type", "executed_at")
    def _compute_display_name(self):
        type_labels = dict(self._fields["action_type"].selection)
        for rec in self:
            label = type_labels.get(rec.action_type, "")
            ts = fields.Datetime.to_string(rec.executed_at) if rec.executed_at else ""
            parts = [p for p in [rec.name or "Cleanup", label, ts] if p]
            rec.display_name = " - ".join(parts)

    @api.model
    def cron_stale_payment_term_cleanup_preview(self):
        """Safe cron: preview stale payment terms and log counts only. No archive."""
        threshold_days = 365
        cutoff = fields.Date.subtract(fields.Date.context_today(self), days=threshold_days)
        domain = [("active", "=", True)]
        terms = self.env["account.payment.term"].search(domain)
        stale_terms = self.env["account.payment.term"].browse()
        for term in terms:
            last_used = self._get_last_posted_invoice_date(term)
            if not last_used or last_used < cutoff:
                stale_terms |= term
        detail_lines = [
            "Cron dry-run preview (no archive performed).",
            "Threshold days: %s" % threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(cutoff),
            "Active terms scanned: %s" % len(terms),
            "Stale/never-used terms found: %s" % len(stale_terms),
        ]
        for term in stale_terms[:50]:
            last_used = self._get_last_posted_invoice_date(term)
            detail_lines.append(
                "- [%s] %s (company=%s, last_used=%s)"
                % (
                    term.id,
                    term.display_name,
                    term.company_id.display_name if term.company_id else "Shared",
                    fields.Date.to_string(last_used) if last_used else "never",
                )
            )
        if len(stale_terms) > 50:
            detail_lines.append("... (%s more)" % (len(stale_terms) - 50))
        self.create(
            {
                "name": "Stale Payment Term Cleanup (Cron)",
                "action_type": "cron_preview",
                "threshold_days": threshold_days,
                "include_never_used": True,
                "include_shared_terms": True,
                "terms_found": len(stale_terms),
                "terms_archived": 0,
                "detail": "\n".join(detail_lines),
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )
        return True

    @api.model
    def _get_last_posted_invoice_date(self, term):
        """Return the most recent posted invoice/refund date using this payment term, or False."""
        Move = self.env["account.move"]
        # TODO(20.0): confirm account.move field name for payment term in Odoo 20 source.
        # 18.0 uses invoice_payment_term_id; defensive fallback kept for safety.
        term_field = "invoice_payment_term_id" if "invoice_payment_term_id" in Move._fields else False
        if not term_field:
            return False
        domain = [
            (term_field, "=", term.id),
            ("state", "=", "posted"),
            ("move_type", "in", ("out_invoice", "out_refund", "in_invoice", "in_refund")),
        ]
        # Prefer invoice_date, fallback to date.
        order = "invoice_date desc, date desc, id desc"
        move = Move.search(domain, order=order, limit=1)
        if not move:
            return False
        return move.invoice_date or move.date or False
