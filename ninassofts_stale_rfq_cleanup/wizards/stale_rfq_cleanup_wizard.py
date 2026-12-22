# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort): validate purchase.order fields/states and notification action on Odoo 20.
import base64
import csv
import io

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

RFQ_STATES = ("draft", "sent", "to approve")


class StaleRfqCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.rfq.cleanup.wizard"
    _description = "Stale RFQ Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Older Than (Days)",
        default=30,
        required=True,
        help="RFQs whose selected date is older than this number of days are candidates.",
    )
    date_basis = fields.Selection(
        selection=[
            ("create_date", "Creation Date"),
            ("date_order", "Order Deadline/Date"),
        ],
        string="Date Basis",
        default="create_date",
        required=True,
    )
    buyer_id = fields.Many2one(
        comodel_name="res.users",
        string="Buyer",
        help="Optional filter on the purchase representative.",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Vendor",
        help="Optional filter on the vendor.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.rfq.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    candidate_count = fields.Integer(string="Candidates", compute="_compute_counts")
    selected_count = fields.Integer(string="Selected", compute="_compute_counts")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_counts(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    def _get_cutoff(self):
        self.ensure_one()
        if self.threshold_days < 0:
            raise UserError(_("Threshold days must be zero or greater."))
        return fields.Datetime.now() - timedelta(days=self.threshold_days)

    def _get_domain(self):
        self.ensure_one()
        cutoff = self._get_cutoff()
        domain = [
            ("state", "in", list(RFQ_STATES)),
            (self.date_basis, "!=", False),
            (self.date_basis, "<=", cutoff),
        ]
        if self.buyer_id:
            domain.append(("user_id", "=", self.buyer_id.id))
        if self.partner_id:
            domain.append(("partner_id", "=", self.partner_id.id))
        return domain

    def _prepare_line_vals(self, order):
        self.ensure_one()
        date_value = order[self.date_basis]
        now = fields.Datetime.now()
        age_days = 0
        if date_value:
            delta = now - fields.Datetime.to_datetime(date_value)
            age_days = max(delta.days, 0)
        return {
            "selected": True,
            "order_id": order.id,
            "partner_id": order.partner_id.id,
            "buyer_id": order.user_id.id,
            "date_value": date_value,
            "state": order.state,
            "age_days": age_days,
            "currency_id": order.currency_id.id,
            "amount_total": order.amount_total,
        }

    def action_compute_preview(self):
        self.ensure_one()
        domain = self._get_domain()
        orders = self.env["purchase.order"].search(domain, order="%s asc, id asc" % self.date_basis)
        self.line_ids = [fields.Command.clear()] + [
            fields.Command.create(self._prepare_line_vals(order)) for order in orders
        ]
        self.csv_file = False
        self.csv_filename = False
        return self._action_reload()

    def action_reset(self):
        self.ensure_one()
        self.write({
            "threshold_days": 30,
            "date_basis": "create_date",
            "buyer_id": False,
            "partner_id": False,
            "line_ids": [fields.Command.clear()],
            "csv_file": False,
            "csv_filename": False,
        })
        return self._action_reload()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview to export. Compute the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "RFQ",
            "Vendor",
            "Buyer",
            "Date Used",
            "Age (Days)",
            "State",
            "Total",
            "Currency",
            "Selected",
        ])
        for line in self.line_ids:
            writer.writerow([
                line.order_id.name or "",
                line.partner_id.display_name or "",
                line.buyer_id.display_name or "",
                line.date_value or "",
                line.age_days,
                line.state or "",
                line.amount_total,
                line.currency_id.name or "",
                "yes" if line.selected else "no",
            ])

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_rfq_preview_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write({
            "csv_file": content,
            "csv_filename": filename,
        })
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def action_cancel_selected(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.order_id)
        if not selected_lines:
            raise UserError(_("Please select at least one RFQ to cancel."))

        order_ids = selected_lines.mapped("order_id").ids
        result = self.env["ninassofts.stale.rfq.cleanup.log"]._run_cleanup(
            threshold_days=self.threshold_days,
            date_basis=self.date_basis,
            buyer_id=self.buyer_id.id,
            partner_id=self.partner_id.id,
            order_ids=order_ids,
            mode="manual",
        )

        # Refresh preview to reflect current server state after cancellation.
        self.action_compute_preview()

        message = _(
            "Stale RFQ cleanup completed: %(cancelled)s cancelled, %(skipped)s skipped, %(errors)s errors (out of %(total)s candidates).",
            cancelled=result["cancelled"],
            skipped=result["skipped"],
            errors=result["errors"],
            total=result["total"],
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale RFQ Cleanup"),
                "message": message,
                "type": "warning" if (result["skipped"] or result["errors"]) else "success",
                "sticky": bool(result["errors"]),
                "next": {
                    "type": "ir.actions.act_window",
                    "res_model": self._name,
                    "res_id": self.id,
                    "view_mode": "form",
                    "target": "new",
                },
            },
        }

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }


class StaleRfqCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.rfq.cleanup.wizard.line"
    _description = "Stale RFQ Cleanup Wizard Line"
    _order = "date_value asc, id asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.rfq.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Select", default=True)
    order_id = fields.Many2one(
        comodel_name="purchase.order",
        string="RFQ",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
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
    age_days = fields.Integer(string="Age (Days)", readonly=True)
    state = fields.Selection(
        selection=[
            ("draft", "Draft RFQ"),
            ("sent", "RFQ Sent"),
            ("to approve", "To Approve"),
            ("purchase", "Purchase Order"),
            ("done", "Locked"),
            ("cancel", "Cancelled"),
        ],
        string="Status",
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        readonly=True,
        ondelete="set null",
    )
    amount_total = fields.Monetary(
        string="Total",
        currency_field="currency_id",
        readonly=True,
    )

