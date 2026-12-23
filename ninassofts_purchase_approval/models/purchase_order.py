from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    approval_state = fields.Selection(
        [
            ("not_required", "Not Required"),
            ("to_approve", "To Approve"),
            ("approved", "Approved"),
            ("refused", "Refused"),
        ],
        string="Approval Status",
        default="not_required",
        tracking=True,
        copy=False,
        index=True,
    )
    approval_requested_by = fields.Many2one(
        "res.users",
        string="Approval Requested By",
        readonly=True,
        copy=False,
    )
    approval_user_id = fields.Many2one(
        "res.users",
        string="Approved/Refused By",
        readonly=True,
        copy=False,
    )
    approval_date = fields.Datetime(
        string="Approval Date",
        readonly=True,
        copy=False,
    )
    purchase_approval_required = fields.Boolean(
        string="Approval Required",
        compute="_compute_purchase_approval_required",
    )

    @api.depends("amount_total", "currency_id", "company_id", "company_id.purchase_approval_enabled", "company_id.purchase_approval_amount_limit")
    def _compute_purchase_approval_required(self):
        for order in self:
            order.purchase_approval_required = order._is_purchase_approval_required()

    def _is_purchase_approval_required(self):
        self.ensure_one()
        company = self.company_id
        if not company or not company.purchase_approval_enabled:
            return False
        limit = company.purchase_approval_amount_limit or 0.0
        currency = self.currency_id or company.currency_id
        company_currency = company.currency_id
        amount = self.amount_total or 0.0
        if currency and company_currency and currency != company_currency:
            amount = currency._convert(amount, company_currency, company, self.date_order or fields.Date.context_today(self))
        return company_currency.compare_amounts(amount, limit) >= 0

    def button_confirm(self):
        for order in self:
            if order._is_purchase_approval_required() and order.approval_state != "approved":
                raise UserError(_(
                    "This purchase order requires manager approval before confirmation because its total (%(amount)s) is at or above the approval limit (%(limit)s).",
                    amount=order.amount_total,
                    limit=order.company_id.purchase_approval_amount_limit,
                ))
        return super().button_confirm()

    def action_request_purchase_approval(self):
        for order in self:
            if not order._is_purchase_approval_required():
                raise UserError(_("Approval is not required for this purchase order."))
            if order.state in ("purchase", "done", "cancel"):
                raise UserError(_("You cannot request approval for a confirmed or cancelled purchase order."))
            order.write({
                "approval_state": "to_approve",
                "approval_requested_by": self.env.user.id,
                "approval_user_id": False,
                "approval_date": False,
            })
            order.message_post(body=_("Approval requested by %(user)s.", user=self.env.user.display_name))
            order._schedule_purchase_approval_activity()

    def action_approve_purchase_approval(self):
        self._check_purchase_approval_manager()
        for order in self:
            if order.approval_state != "to_approve":
                raise UserError(_("Only purchase orders waiting for approval can be approved."))
            order.write({
                "approval_state": "approved",
                "approval_user_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
            })
            order.message_post(body=_("Purchase order approved by %(user)s.", user=self.env.user.display_name))
            order._feedback_purchase_approval_activity(_("Approved"))

    def action_refuse_purchase_approval(self):
        self._check_purchase_approval_manager()
        for order in self:
            if order.approval_state not in ("to_approve", "approved"):
                raise UserError(_("Only requested or approved purchase orders can be refused."))
            order.write({
                "approval_state": "refused",
                "approval_user_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
            })
            order.message_post(body=_("Purchase order approval refused by %(user)s.", user=self.env.user.display_name))
            order._feedback_purchase_approval_activity(_("Refused"))

    def _check_purchase_approval_manager(self):
        if not self.env.user.has_group("purchase.group_purchase_manager"):
            raise UserError(_("Only Purchase Managers can approve or refuse purchase orders."))

    def _schedule_purchase_approval_activity(self):
        self.ensure_one()
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if not activity_type:
            return
        user = self.user_id or self.env.user
        manager_group = self.env.ref("purchase.group_purchase_manager", raise_if_not_found=False)
        if manager_group:
            managers = self.env["res.users"].search([
                ("groups_id", "in", manager_group.id),
                ("company_ids", "in", self.company_id.id),
            ], limit=1)
            if managers:
                user = managers
        model_id = self.env["ir.model"]._get_id("purchase.order")
        if not model_id:
            return
        existing = self.env["mail.activity"].search([
            ("res_model_id", "=", model_id),
            ("res_id", "=", self.id),
            ("activity_type_id", "=", activity_type.id),
            ("user_id", "=", user.id),
        ], limit=1)
        if existing:
            return
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=user.id,
            summary=_("Purchase order approval required"),
            note=_("Please review and approve this purchase order before confirmation."),
        )

    def _feedback_purchase_approval_activity(self, feedback):
        self.ensure_one()
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if not activity_type:
            return
        activities = self.activity_search(["mail.mail_activity_data_todo"])
        if activities:
            activities.action_feedback(feedback=feedback)

    def _approval_reset_if_needed(self):
        for order in self:
            if order.state in ("purchase", "done", "cancel"):
                continue
            required = order._is_purchase_approval_required()
            if not required:
                if order.approval_state != "not_required":
                    order.write({
                        "approval_state": "not_required",
                        "approval_requested_by": False,
                        "approval_user_id": False,
                        "approval_date": False,
                    })
                continue
            if order.approval_state == "approved":
                order.write({
                    "approval_state": "to_approve",
                    "approval_user_id": False,
                    "approval_date": False,
                })
                order.message_post(body=_("Amount changed after approval: approval is required again."))

    def write(self, vals):
        res = super().write(vals)
        watched = {"order_line", "currency_id", "company_id", "date_order"}
        if watched.intersection(vals.keys()):
            self._approval_reset_if_needed()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._approval_reset_if_needed()
        return orders
