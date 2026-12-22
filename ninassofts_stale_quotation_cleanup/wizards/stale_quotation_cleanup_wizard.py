import base64
import csv
import io
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleQuotationCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.quotation.cleanup.wizard"
    _description = "Stale Quotation Cleanup Wizard"

    threshold_days = fields.Integer(string="Older Than (Days)", required=True, default=30)
    date_basis = fields.Selection(
        [("create_date", "Creation Date"), ("date_order", "Quotation Date")],
        string="Date Basis",
        required=True,
        default="create_date",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Salesperson",
        domain="[('share', '=', False)]",
        help="Optional filter: only quotations assigned to this salesperson.",
    )
    team_id = fields.Many2one(
        "crm.team",
        string="Sales Team",
        help="Optional filter: only quotations assigned to this sales team.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        help="Optional filter: only quotations for this customer.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.quotation.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(string="Preview Count", compute="_compute_preview_count")
    selected_count = fields.Integer(string="Selected Count", compute="_compute_preview_count")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)
            wizard.selected_count = len(wizard.line_ids.filtered("selected"))

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.now() - timedelta(days=self.threshold_days)

    def _get_stale_quotation_domain(self):
        self.ensure_one()
        if self.threshold_days < 1:
            raise UserError(_("The threshold must be at least 1 day."))
        cutoff = self._get_cutoff_datetime()
        domain = [
            ("state", "in", ("draft", "sent")),
            (self.date_basis, "!=", False),
            (self.date_basis, "<=", fields.Datetime.to_string(cutoff)),
        ]
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        if self.team_id:
            domain.append(("team_id", "=", self.team_id.id))
        if self.partner_id:
            domain.append(("partner_id", "=", self.partner_id.id))
        # Multi-company safety: restrict to accessible companies by default via record rules;
        # also limit to current company to avoid accidental cross-company actions.
        if self.env.company:
            domain.append(("company_id", "=", self.env.company.id))
        return domain

    def _get_stale_quotations(self):
        self.ensure_one()
        return self.env["sale.order"].search(self._get_stale_quotation_domain(), order="create_date asc, id asc")

    def _reopen_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Stale Quotation Cleanup"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }

    def action_compute_preview(self):
        self.ensure_one()
        self._check_admin_access()
        orders = self._get_stale_quotations()
        self.line_ids.unlink()
        lines_vals = []
        for order in orders:
            # Defensive filter: never include confirmed/sale/done/cancel orders.
            if order.state not in ("draft", "sent"):
                continue
            lines_vals.append(
                {
                    "wizard_id": self.id,
                    "selected": True,
                    "order_id": order.id,
                }
            )
        if lines_vals:
            self.env["ninassofts.stale.quotation.cleanup.wizard.line"].create(lines_vals)
        self.csv_file = False
        self.csv_filename = False
        return self._reopen_wizard()

    def action_reset(self):
        self.ensure_one()
        self._check_admin_access()
        self.line_ids.unlink()
        self.write(
            {
                "threshold_days": 30,
                "date_basis": "create_date",
                "user_id": False,
                "team_id": False,
                "partner_id": False,
                "csv_file": False,
                "csv_filename": False,
            }
        )
        return self._reopen_wizard()

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no preview to export. Please compute the preview first."))
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Order",
                "Customer",
                "Quotation Date",
                "Creation Date",
                "Amount Total",
                "Currency",
                "State",
                "Salesperson",
                "Sales Team",
                "Selected",
            ]
        )
        for line in self.line_ids.sorted(
            key=lambda l: (
                fields.Datetime.to_string(l.create_date_order) if l.create_date_order else "",
                l.order_name or "",
            )
        ):
            writer.writerow(
                [
                    line.order_name or "",
                    line.partner_id.display_name or "",
                    fields.Datetime.to_string(line.date_order) if line.date_order else "",
                    fields.Datetime.to_string(line.create_date_order) if line.create_date_order else "",
                    line.amount_total or 0.0,
                    line.currency_id.name or "",
                    line.state or "",
                    line.user_id.display_name or "",
                    line.team_id.display_name or "",
                    "Yes" if line.selected else "No",
                ]
            )
        content = output.getvalue().encode("utf-8-sig")
        filename = "stale_quotations_preview_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write(
            {
                "csv_file": base64.b64encode(content),
                "csv_filename": filename,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def action_cancel_selected(self):
        self.ensure_one()
        self._check_admin_access()
        selected_lines = self.line_ids.filtered("selected")
        if not selected_lines:
            raise UserError(_("No quotation is selected. Please select at least one line."))

        cutoff = self._get_cutoff_datetime()
        cancelled_orders = self.env["sale.order"]
        skipped = []
        selected_orders = selected_lines.mapped("order_id").exists()

        for order in selected_orders:
            # Server-side safety checks: never touch confirmed/done/sale orders.
            if order.state not in ("draft", "sent"):
                skipped.append(_("%s: skipped (state is %s)") % (order.name, order.state))
                continue

            basis_dt = order.create_date if self.date_basis == "create_date" else order.date_order
            if not basis_dt:
                skipped.append(_("%s: skipped (missing %s)") % (order.name, self.date_basis))
                continue
            if basis_dt > cutoff:
                skipped.append(_("%s: skipped (not older than threshold)") % order.name)
                continue

            # Re-apply filters server-side to prevent canceling outside the intended scope.
            if self.user_id and order.user_id != self.user_id:
                skipped.append(_("%s: skipped (salesperson mismatch)") % order.name)
                continue
            if self.team_id and order.team_id != self.team_id:
                skipped.append(_("%s: skipped (team mismatch)") % order.name)
                continue
            if self.partner_id and order.partner_id != self.partner_id:
                skipped.append(_("%s: skipped (customer mismatch)") % order.name)
                continue
            if self.env.company and order.company_id != self.env.company:
                skipped.append(_("%s: skipped (company mismatch)") % order.name)
                continue

            try:
                # action_cancel is the standard sale.order cancellation method.
                # We only call it for draft/sent quotations after server-side checks.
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

        detail_lines = []
        if cancelled_orders:
            detail_lines.append(_("Cancelled: %s") % ", ".join(cancelled_orders.mapped("name")))
        if skipped:
            detail_lines.append(_("Skipped:") + "\n- " + "\n- ".join(skipped))

        self.env["ninassofts.stale.quotation.cleanup.log"].create(
            {
                "executed_at": fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "threshold_days": self.threshold_days,
                "date_basis": self.date_basis,
                "filter_user_id": self.user_id.id or False,
                "filter_team_id": self.team_id.id or False,
                "filter_partner_id": self.partner_id.id or False,
                "action_mode": "cancel",
                "total_previewed": len(self.line_ids),
                "total_selected": len(selected_lines),
                "total_cancelled": len(cancelled_orders),
                "total_skipped": len(skipped),
                "status": status,
                "detail": "\n\n".join(detail_lines) if detail_lines else _("No action performed."),
                "order_names": ", ".join(cancelled_orders.mapped("name")),
                "company_id": self.env.company.id,
            }
        )

        # Refresh preview to reflect current state.
        return self.action_compute_preview()

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators are allowed to run stale quotation cleanup."))


class StaleQuotationCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.quotation.cleanup.wizard.line"
    _description = "Stale Quotation Cleanup Wizard Line"
    _order = "create_date_order asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.quotation.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Select", default=True)
    order_id = fields.Many2one(
        "sale.order",
        string="Quotation",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    order_name = fields.Char(related="order_id.name", string="Order", readonly=True)
    partner_id = fields.Many2one(related="order_id.partner_id", string="Customer", readonly=True)
    date_order = fields.Datetime(related="order_id.date_order", string="Quotation Date", readonly=True)
    create_date_order = fields.Datetime(related="order_id.create_date", string="Created On", readonly=True)
    amount_total = fields.Monetary(
        related="order_id.amount_total",
        string="Total",
        currency_field="currency_id",
        readonly=True,
    )
    currency_id = fields.Many2one(related="order_id.currency_id", string="Currency", readonly=True)
    state = fields.Selection(related="order_id.state", string="Status", readonly=True)
    user_id = fields.Many2one(related="order_id.user_id", string="Salesperson", readonly=True)
    team_id = fields.Many2one(related="order_id.team_id", string="Sales Team", readonly=True)
    company_id = fields.Many2one(related="order_id.company_id", string="Company", readonly=True)
