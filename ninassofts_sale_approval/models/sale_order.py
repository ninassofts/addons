from odoo import _, api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    approval_state = fields.Selection(
        selection=[
            ("not_required", "Not Required"),
            ("to_approve", "To Approve"),
            ("approved", "Approved"),
            ("refused", "Refused"),
        ],
        string="Approval Status",
        default="not_required",
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    approval_requested_by = fields.Many2one(
        comodel_name="res.users",
        string="Approval Requested By",
        readonly=True,
        copy=False,
    )
    approval_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Approved/Refused By",
        readonly=True,
        copy=False,
    )
    approval_date = fields.Datetime(
        string="Approval Date",
        readonly=True,
        copy=False,
    )
    sale_approval_required = fields.Boolean(
        string="Approval Required",
        compute="_compute_sale_approval_required",
    )

    @api.depends(
        "company_id",
        "company_id.sale_approval_enabled",
        "company_id.sale_approval_amount_limit",
        "amount_total",
        "currency_id",
        "date_order",
    )
    def _compute_sale_approval_required(self):
        for order in self:
            company = order.company_id
            if not company or not company.sale_approval_enabled:
                order.sale_approval_required = False
                continue
            company_currency = company.currency_id
            order_currency = order.currency_id or company_currency
            if not order_currency or not company_currency:
                order.sale_approval_required = False
                continue
            date = order.date_order or fields.Datetime.now()
            amount_in_company = order_currency._convert(
                order.amount_total,
                company_currency,
                company,
                date,
            )
            order.sale_approval_required = (
                company_currency.compare_amounts(amount_in_company, company.sale_approval_amount_limit) >= 0
            )

    def _is_sale_approval_required(self):
        self.ensure_one()
        company = self.company_id
        if not company.sale_approval_enabled:
            return False
        limit = company.sale_approval_amount_limit
        company_currency = company.currency_id
        order_currency = self.currency_id or company_currency
        date = self.date_order or fields.Datetime.now()
        amount_in_company = order_currency._convert(
            self.amount_total,
            company_currency,
            company,
            date,
        )
        return company_currency.compare_amounts(amount_in_company, limit) >= 0

    def _check_sale_approval_before_confirm(self):
        for order in self:
            if order.state in ("cancel",):
                continue
            if order._is_sale_approval_required() and order.approval_state != "approved":
                raise UserError(
                    _(
                        "Sales Order %(order)s requires manager approval before confirmation "
                        "because its total (%(amount)s) reaches the approval limit (%(limit)s). "
                        "Current approval status: %(state)s.",
                        order=order.display_name or order.name or _("New"),
                        amount=order.currency_id.format(order.amount_total),
                        limit=order.company_id.currency_id.format(
                            order.company_id.sale_approval_amount_limit
                        ),
                        state=dict(order._fields["approval_state"].selection).get(
                            order.approval_state, order.approval_state
                        ),
                    )
                )

    def action_confirm(self):
        self._check_sale_approval_before_confirm()
        return super().action_confirm()

    def _check_sale_approval_manager_rights(self):
        if not self.env.user.has_group("sales_team.group_sale_manager"):
            raise UserError(_("Only Sales Managers can approve or refuse sale approvals."))

    def action_request_sale_approval(self):
        for order in self:
            if order.state in ("sale", "done", "cancel"):
                raise UserError(
                    _("Only draft or sent quotations can request approval.")
                )
            if not order._is_sale_approval_required():
                raise UserError(
                    _("Sales Order %s does not require approval.", order.display_name)
                )
            if order.approval_state == "approved":
                raise UserError(
                    _("Sales Order %s is already approved.", order.display_name)
                )
        self.write(
            {
                "approval_state": "to_approve",
                "approval_requested_by": self.env.user.id,
                "approval_user_id": False,
                "approval_date": False,
            }
        )
        for order in self:
            order.message_post(
                body=_("Approval requested by %s.", self.env.user.display_name),
                subtype_xmlid="mail.mt_note",
            )
            order._schedule_sale_approval_activity()
        return True

    def action_approve_sale_approval(self):
        self._check_sale_approval_manager_rights()
        for order in self:
            if order.state in ("sale", "done", "cancel"):
                raise UserError(
                    _("Only draft or sent quotations can be approved.")
                )
            if not order._is_sale_approval_required():
                raise UserError(
                    _("Sales Order %s does not require approval.", order.display_name)
                )
        self.write(
            {
                "approval_state": "approved",
                "approval_user_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
            }
        )
        for order in self:
            order.message_post(
                body=_("Approval granted by %s.", self.env.user.display_name),
                subtype_xmlid="mail.mt_note",
            )
            order._feedback_sale_approval_activities(_("Approved"))
        return True

    def action_refuse_sale_approval(self):
        self._check_sale_approval_manager_rights()
        for order in self:
            if order.state in ("sale", "done", "cancel"):
                raise UserError(
                    _("Only draft or sent quotations can be refused.")
                )
            if not order._is_sale_approval_required() and order.approval_state != "to_approve":
                raise UserError(
                    _("Sales Order %s does not require approval.", order.display_name)
                )
        self.write(
            {
                "approval_state": "refused",
                "approval_user_id": self.env.user.id,
                "approval_date": fields.Datetime.now(),
            }
        )
        for order in self:
            order.message_post(
                body=_("Approval refused by %s.", self.env.user.display_name),
                subtype_xmlid="mail.mt_note",
            )
            order._feedback_sale_approval_activities(_("Refused"))
        return True

    def _schedule_sale_approval_activity(self):
        self.ensure_one()
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if not activity_type:
            return
        responsible = self.team_id.user_id
        manager_group = self.env.ref("sales_team.group_sale_manager", raise_if_not_found=False)
        if responsible and manager_group and manager_group not in responsible.groups_id:
            responsible = False
        if not responsible and manager_group:
            responsible = self.env["res.users"].search(
                [
                    ("groups_id", "in", manager_group.id),
                    ("share", "=", False),
                    ("company_ids", "in", self.company_id.id),
                ],
                limit=1,
                order="id",
            )
        if not responsible:
            return
        summary = _("Sale order approval required")
        existing = self.activity_ids.filtered(
            lambda activity: (
                activity.activity_type_id == activity_type
                and activity.user_id == responsible
                and activity.summary == summary
            )
        )
        if existing:
            return
        self.activity_schedule(
            activity_type_id=activity_type.id,
            summary=summary,
            note=_(
                "Please review and approve sales order %(order)s (total: %(amount)s).",
                order=self.display_name,
                amount=self.currency_id.format(self.amount_total),
            ),
            user_id=responsible.id,
        )

    def _feedback_sale_approval_activities(self, feedback):
        self.ensure_one()
        activity_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        if not activity_type:
            return
        summary = _("Sale order approval required")
        activities = self.activity_ids.filtered(
            lambda activity: (
                activity.activity_type_id == activity_type
                and activity.summary == summary
            )
        )
        if activities:
            activities.action_feedback(feedback=feedback)

    def _recompute_sale_approval_state(self):
        for order in self:
            if order.state in ("sale", "done", "cancel"):
                continue
            required = order._is_sale_approval_required()
            if not required:
                if order.approval_state != "not_required":
                    order.write(
                        {
                            "approval_state": "not_required",
                            "approval_requested_by": False,
                            "approval_user_id": False,
                            "approval_date": False,
                        }
                    )
                continue
            if order.approval_state == "approved":
                order.write(
                    {
                        "approval_state": "to_approve",
                        "approval_user_id": False,
                        "approval_date": False,
                    }
                )
                order.message_post(
                    body=_("Approval was reset because the order amount changed and still exceeds the approval limit."),
                    subtype_xmlid="mail.mt_note",
                )

    def write(self, vals):
        res = super().write(vals)
        approval_fields = {
            "approval_state",
            "approval_requested_by",
            "approval_user_id",
            "approval_date",
        }
        if approval_fields.intersection(vals.keys()):
            return res
        trigger_fields = {"order_line", "currency_id", "company_id", "date_order"}
        if trigger_fields.intersection(vals.keys()):
            self._recompute_sale_approval_state()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._recompute_sale_approval_state()
        return orders
