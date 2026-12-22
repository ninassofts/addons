from odoo import _, api, fields, models

# TODO(Odoo 20.0): Validate ORM/API compatibility on a real Odoo 20 runtime
# (sequence usage, company defaults, ondelete behavior, and security model).


class StaleReorderingRuleCleanupLog(models.Model):
    _name = "ninassofts.stale.reordering.rule.cleanup.log"
    _description = "Stale Reordering Rule Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
    )
    executed_by_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", required=True, readonly=True)
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        readonly=True,
        ondelete="set null",
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        readonly=True,
        ondelete="set null",
    )
    categ_id = fields.Many2one(
        "product.category",
        string="Product Category",
        readonly=True,
        ondelete="set null",
    )
    include_zero_rules_only = fields.Boolean(string="Zero Min/Max Only", readonly=True)
    candidate_count = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="restrict",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.reordering.rule.cleanup.log.line",
        "log_id",
        string="Details",
        readonly=True,
    )
    note = fields.Text(string="Notes", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "ninassofts.stale.reordering.rule.cleanup.log"
                ) or fields.Datetime.now().strftime("SRRC-%Y%m%d-%H%M%S")
        return super().create(vals_list)


class StaleReorderingRuleCleanupLogLine(models.Model):
    _name = "ninassofts.stale.reordering.rule.cleanup.log.line"
    _description = "Stale Reordering Rule Cleanup Log Line"
    _order = "id desc"

    log_id = fields.Many2one(
        "ninassofts.stale.reordering.rule.cleanup.log",
        string="Log",
        required=True,
        ondelete="cascade",
        index=True,
    )
    orderpoint_id = fields.Many2one(
        "stock.warehouse.orderpoint",
        string="Reordering Rule",
        ondelete="set null",
        readonly=True,
    )
    orderpoint_display = fields.Char(string="Rule Reference", readonly=True)
    product_id = fields.Many2one(
        "product.product",
        string="Product",
        readonly=True,
        ondelete="set null",
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        readonly=True,
        ondelete="set null",
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        readonly=True,
        ondelete="set null",
    )
    product_min_qty = fields.Float(string="Min Quantity", readonly=True)
    product_max_qty = fields.Float(string="Max Quantity", readonly=True)
    last_activity_date = fields.Datetime(string="Last Activity", readonly=True)
    action_taken = fields.Selection(
        [
            ("candidate", "Candidate"),
            ("archived", "Archived"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
        default="candidate",
    )
    message = fields.Char(string="Message", readonly=True)
