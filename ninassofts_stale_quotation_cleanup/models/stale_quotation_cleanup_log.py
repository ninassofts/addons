from datetime import timedelta

from odoo import _, api, fields, models


class StaleQuotationCleanupLog(models.Model):
    _name = "ninassofts.stale.quotation.cleanup.log"
    _description = "Stale Quotation Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(string="Reference", required=True, default="New", copy=False, readonly=True)
    executed_at = fields.Datetime(string="Executed At", required=True, default=fields.Datetime.now, readonly=True)
    executed_by_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    date_basis = fields.Selection(
        [("create_date", "Creation Date"), ("date_order", "Quotation Date")],
        string="Date Basis",
        readonly=True,
    )
    filter_user_id = fields.Many2one("res.users", string="Salesperson Filter", readonly=True, ondelete="set null")
    filter_team_id = fields.Many2one("crm.team", string="Sales Team Filter", readonly=True, ondelete="set null")
    filter_partner_id = fields.Many2one("res.partner", string="Customer Filter", readonly=True, ondelete="set null")
    action_mode = fields.Selection(
        [("cancel", "Cancel")],
        string="Action",
        default="cancel",
        required=True,
        readonly=True,
    )
    total_previewed = fields.Integer(string="Previewed", readonly=True)
    total_selected = fields.Integer(string="Selected", readonly=True)
    total_cancelled = fields.Integer(string="Cancelled", readonly=True)
    total_skipped = fields.Integer(string="Skipped", readonly=True)
    status = fields.Selection(
        [("done", "Done"), ("partial", "Partial"), ("failed", "Failed")],
        string="Status",
        readonly=True,
    )
    detail = fields.Text(string="Details", readonly=True)
    order_names = fields.Text(string="Affected Quotations", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="restrict",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                executed_at = vals.get("executed_at") or fields.Datetime.now()
                if isinstance(executed_at, str):
                    executed_at_str = executed_at
                else:
                    executed_at_str = fields.Datetime.to_string(executed_at)
                vals["name"] = f"SC/{executed_at_str}"
        return super().create(vals_list)

    @api.model
    def _cron_cancel_stale_quotations(self):
        """Optional cron (disabled by default).

        Safety defaults:
        - Does nothing unless ninassofts_stale_quotation_cleanup.cron_threshold_days > 0.
        - Only cancels quotations in draft/sent state.
        - Logs the outcome.
        """
        params = self.env["ir.config_parameter"].sudo()
        threshold_raw = params.get_param("ninassofts_stale_quotation_cleanup.cron_threshold_days", "0")
        date_basis = params.get_param("ninassofts_stale_quotation_cleanup.cron_date_basis", "create_date")
        try:
            threshold_days = int(threshold_raw)
        except (TypeError, ValueError):
            threshold_days = 0

        if threshold_days < 1:
            return False
        if date_basis not in ("create_date", "date_order"):
            date_basis = "create_date"

        cutoff = fields.Datetime.now() - timedelta(days=threshold_days)
        domain = [
            ("state", "in", ("draft", "sent")),
            (date_basis, "!=", False),
            (date_basis, "<=", fields.Datetime.to_string(cutoff)),
        ]
        orders = self.env["sale.order"].search(domain, order="create_date asc, id asc")

        cancelled_orders = self.env["sale.order"]
        skipped = []
        for order in orders:
            if order.state not in ("draft", "sent"):
                skipped.append(_("%s: skipped (state is %s)") % (order.name, order.state))
                continue
            basis_dt = order.create_date if date_basis == "create_date" else order.date_order
            if not basis_dt or basis_dt > cutoff:
                skipped.append(_("%s: skipped (not older than threshold)") % order.name)
                continue
            try:
                order.action_cancel()
                if order.state == "cancel":
                    cancelled_orders |= order
                else:
                    skipped.append(_("%s: skipped (cancel did not complete)") % order.name)
            except Exception as exc:  # pylint: disable=broad-except
                skipped.append(_("%s: skipped (%s)") % (order.name, str(exc)))

        status = "done"
        if cancelled_orders and skipped:
            status = "partial"
        elif not cancelled_orders and skipped:
            status = "failed"
        elif not cancelled_orders and not skipped:
            status = "done"

        detail_lines = []
        if cancelled_orders:
            detail_lines.append(_("Cancelled: %s") % ", ".join(cancelled_orders.mapped("name")))
        if skipped:
            detail_lines.append(_("Skipped:") + "\n- " + "\n- ".join(skipped))
        if not detail_lines:
            detail_lines.append(_("No stale quotations matched the cron criteria."))

        self.create(
            {
                "executed_at": fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "threshold_days": threshold_days,
                "date_basis": date_basis,
                "action_mode": "cancel",
                "total_previewed": len(orders),
                "total_selected": len(orders),
                "total_cancelled": len(cancelled_orders),
                "total_skipped": len(skipped),
                "status": status,
                "detail": "\n\n".join(detail_lines),
                "order_names": ", ".join(cancelled_orders.mapped("name")),
                "company_id": self.env.company.id if self.env.company else False,
            }
        )
        return True
