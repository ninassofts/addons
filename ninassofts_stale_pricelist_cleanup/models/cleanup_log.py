from odoo import _, api, fields, models


class StalePricelistCleanupLog(models.Model):
    _name = "ninassofts.stale.pricelist.cleanup.log"
    _description = "Stale Pricelist Cleanup Log"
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
    include_never_used = fields.Boolean(string="Include Never Used", readonly=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency Filter",
        readonly=True,
        ondelete="set null",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="restrict",
    )
    candidate_count = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    line_ids = fields.One2many(
        "ninassofts.stale.pricelist.cleanup.log.line",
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
                    "ninassofts.stale.pricelist.cleanup.log"
                ) or fields.Datetime.now().strftime("SPC-%Y%m%d-%H%M%S")
        return super().create(vals_list)


class StalePricelistCleanupLogLine(models.Model):
    _name = "ninassofts.stale.pricelist.cleanup.log.line"
    _description = "Stale Pricelist Cleanup Log Line"
    _order = "id desc"

    log_id = fields.Many2one(
        "ninassofts.stale.pricelist.cleanup.log",
        string="Log",
        required=True,
        ondelete="cascade",
        index=True,
    )
    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Pricelist",
        ondelete="set null",
        readonly=True,
    )
    pricelist_display = fields.Char(string="Pricelist Reference", readonly=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        readonly=True,
        ondelete="set null",
    )
    pricelist_company_id = fields.Many2one(
        "res.company",
        string="Pricelist Company",
        readonly=True,
        ondelete="set null",
    )
    last_confirmed_order_date = fields.Datetime(
        string="Last Confirmed Order",
        readonly=True,
        help="Date of the most recent confirmed sale order using this pricelist (if any).",
    )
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
