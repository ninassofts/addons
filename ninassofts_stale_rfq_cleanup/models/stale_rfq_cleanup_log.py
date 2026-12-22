# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): validate ORM/API against Odoo 20 source (translation _, cron, purchase.order fields).
import logging

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

RFQ_STATES = ("draft", "sent", "to approve")


class StaleRfqCleanupLog(models.Model):
    _name = "ninassofts.stale.rfq.cleanup.log"
    _description = "Stale RFQ Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(
        string="Reference",
        required=True,
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
    )
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    date_basis = fields.Selection(
        selection=[
            ("create_date", "Creation Date"),
            ("date_order", "Order Deadline/Date"),
        ],
        string="Date Basis",
        readonly=True,
    )
    buyer_id = fields.Many2one(
        comodel_name="res.users",
        string="Buyer Filter",
        readonly=True,
        ondelete="set null",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Vendor Filter",
        readonly=True,
        ondelete="set null",
    )
    total_candidates = fields.Integer(string="Candidates", readonly=True)
    cancelled_count = fields.Integer(string="Cancelled", readonly=True)
    skipped_count = fields.Integer(string="Skipped", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)
    mode = fields.Selection(
        selection=[
            ("manual", "Manual Wizard"),
            ("cron", "Scheduled Action"),
        ],
        string="Mode",
        default="manual",
        required=True,
        readonly=True,
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.rfq.cleanup.log.line",
        inverse_name="log_id",
        string="Details",
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                # No dedicated sequence to keep module minimal; use timestamp-based ref.
                vals["name"] = fields.Datetime.now().strftime("SRFQ/%Y%m%d/%H%M%S")
        records = super().create(vals_list)
        # Ensure uniqueness when multiple records are created in the same second.
        for index, record in enumerate(records):
            if len(records) > 1:
                record.name = "%s/%s" % (record.name, index + 1)
        return records

    @api.model
    def _get_stale_rfq_domain(self, threshold_days, date_basis="create_date", buyer_id=False, partner_id=False):
        """Build the domain for stale RFQ candidates.

        Only RFQ states are included (draft, sent, to approve). Confirmed/locked/done
        purchase orders are never targeted.
        """
        if not isinstance(threshold_days, int) or threshold_days < 0:
            raise UserError(_("Threshold days must be a non-negative integer."))
        if date_basis not in ("create_date", "date_order"):
            raise UserError(_("Invalid date basis."))

        cutoff = fields.Datetime.now() - timedelta(days=threshold_days)
        domain = [
            ("state", "in", list(RFQ_STATES)),
            (date_basis, "!=", False),
            (date_basis, "<=", cutoff),
        ]
        if buyer_id:
            domain.append(("user_id", "=", int(buyer_id)))
        if partner_id:
            domain.append(("partner_id", "=", int(partner_id)))
        return domain

    @api.model
    def _is_stale_rfq_candidate(self, order, threshold_days, date_basis, cutoff):
        """Server-side safety check for a single order before cancellation."""
        if not order or not order.exists():
            return False, _("Order no longer exists.")
        if order.state not in RFQ_STATES:
            return False, _("Order state is no longer an RFQ state (%s).") % (order.state,)
        date_value = order[date_basis]
        if not date_value:
            return False, _("Order has no value for %s.") % (date_basis,)
        if date_value > cutoff:
            return False, _("Order is no longer older than the threshold.")
        return True, ""

    @api.model
    def cron_cleanup_stale_rfqs(self):
        """Cron entry point (disabled by default).

        Uses conservative defaults: 90 days, creation date, no filters.
        Only RFQ states are cancelled; confirmed/locked/done orders are never touched.
        """
        self._run_cleanup(
            threshold_days=90,
            date_basis="create_date",
            buyer_id=False,
            partner_id=False,
            order_ids=False,
            mode="cron",
        )

    @api.model
    def _run_cleanup(self, threshold_days, date_basis, buyer_id=False, partner_id=False, order_ids=False, mode="manual"):
        """Execute cleanup with server-side rechecks and create an audit log."""
        cutoff = fields.Datetime.now() - timedelta(days=threshold_days)
        domain = self._get_stale_rfq_domain(
            threshold_days=threshold_days,
            date_basis=date_basis,
            buyer_id=buyer_id,
            partner_id=partner_id,
        )
        if order_ids:
            # When explicit IDs are provided, fetch them and validate each one server-side.
            orders = self.env["purchase.order"].browse(list(set(order_ids))).exists()
        else:
            orders = self.env["purchase.order"].search(domain)

        log_vals = {
            "run_date": fields.Datetime.now(),
            "executed_by_id": self.env.user.id,
            "threshold_days": threshold_days,
            "date_basis": date_basis,
            "buyer_id": buyer_id or False,
            "partner_id": partner_id or False,
            "total_candidates": len(orders),
            "cancelled_count": 0,
            "skipped_count": 0,
            "error_count": 0,
            "mode": mode,
        }
        line_commands = []
        cancelled = 0
        skipped = 0
        errors = 0

        for order in orders:
            eligible, reason = self._is_stale_rfq_candidate(order, threshold_days, date_basis, cutoff)
            date_value = order[date_basis] if date_basis in order._fields else False
            base_line = {
                "order_id": order.id,
                "order_name": order.name or str(order.id),
                "partner_id": order.partner_id.id if order.partner_id else False,
                "buyer_id": order.user_id.id if order.user_id else False,
                "date_value": date_value,
                "state_before": order.state,
            }
            if not eligible:
                skipped += 1
                line_commands.append(fields.Command.create({
                    **base_line,
                    "action": "skipped",
                    "message": reason,
                }))
                continue

            try:
                # Defensive: only use button_cancel when present and state is still RFQ.
                if not hasattr(order, "button_cancel"):
                    raise UserError(_("Purchase order does not support button_cancel()."))
                order.button_cancel()
                # Post-check: ensure the order is actually cancelled.
                if order.state != "cancel":
                    raise UserError(
                        _("Order was not cancelled (current state: %s).") % (order.state,)
                    )
                cancelled += 1
                line_commands.append(fields.Command.create({
                    **base_line,
                    "action": "cancelled",
                    "message": _("RFQ cancelled."),
                }))
            except Exception as exc:
                errors += 1
                _logger.exception("Stale RFQ cleanup failed for purchase.order %s", order.id)
                line_commands.append(fields.Command.create({
                    **base_line,
                    "action": "error",
                    "message": str(exc)[:500],
                }))

        log_vals.update({
            "cancelled_count": cancelled,
            "skipped_count": skipped,
            "error_count": errors,
            "line_ids": line_commands,
        })
        log = self.create(log_vals)
        return {
            "log": log,
            "cancelled": cancelled,
            "skipped": skipped,
            "errors": errors,
            "total": len(orders),
        }


class StaleRfqCleanupLogLine(models.Model):
    _name = "ninassofts.stale.rfq.cleanup.log.line"
    _description = "Stale RFQ Cleanup Log Line"
    _order = "id desc"

    log_id = fields.Many2one(
        comodel_name="ninassofts.stale.rfq.cleanup.log",
        string="Cleanup Log",
        required=True,
        ondelete="cascade",
        index=True,
    )
    order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="RFQ",
        readonly=True,
        ondelete="set null",
    )
    order_name = fields.Char(string="RFQ Reference", readonly=True)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Vendor",
        readonly=True,
        ondelete="set null",
    )
    buyer_id = fields.Many2one(
        comodel_name="res.users",
        string="Buyer",
        readonly=True,
        ondelete="set null",
    )
    date_value = fields.Datetime(string="Date Used", readonly=True)
    state_before = fields.Char(string="State Before", readonly=True)
    action = fields.Selection(
        selection=[
            ("cancelled", "Cancelled"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    message = fields.Char(string="Message", readonly=True)

