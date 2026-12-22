# -*- coding: utf-8 -*-

# TODO(20.0): Best-effort port from 18.0. Verify against Odoo 20.0 source:
# - ORM/API signatures, field names, cron/view schema, action_archive behavior.


from odoo import _, api, fields, models


class StaleProductCleanupLog(models.Model):
    _name = "ninassofts.stale.product.cleanup.log"
    _description = "Stale Product Cleanup Log"
    _order = "executed_at desc, id desc"
    _rec_name = "name"

    name = fields.Char(
        string="Reference",
        required=True,
        default=lambda self: _("Stale Product Cleanup"),
        copy=False,
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
        index=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", required=True, default=180)
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Category Filter",
        ondelete="set null",
    )
    include_never_sold = fields.Boolean(string="Include Never Sold", default=True)
    exclude_if_recent_quotation = fields.Boolean(string="Exclude Recent Quotation", default=False)
    candidate_count = fields.Integer(string="Candidate Count", readonly=True)
    archived_count = fields.Integer(string="Archived Count", readonly=True)
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.product.cleanup.log.line",
        inverse_name="log_id",
        string="Details",
    )
    note = fields.Text(string="Note")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("Stale Product Cleanup")) == _("Stale Product Cleanup"):
                timestamp = fields.Datetime.now()
                vals["name"] = _("Stale Cleanup %s") % fields.Datetime.to_string(timestamp)
        return super().create(vals_list)

    @api.model
    def cron_run_cleanup(self):
        """Optional cron entry point (disabled by default).
        Runs a dry-run preview and logs candidates. It does NOT archive products
        automatically to avoid destructive unattended actions.
        """
        wizard = self.env["ninassofts.stale.product.cleanup.wizard"].create({
            "threshold_days": 365,
            "include_never_sold": True,
            "exclude_if_recent_quotation": False,
        })
        wizard.action_preview()
        log = self.create({
            "threshold_days": wizard.threshold_days,
            "include_never_sold": wizard.include_never_sold,
            "exclude_if_recent_quotation": wizard.exclude_if_recent_quotation,
            "candidate_count": len(wizard.line_ids),
            "archived_count": 0,
            "note": _("Cron dry-run only: no product was archived automatically."),
            "line_ids": [
                fields.Command.create({
                    "product_tmpl_id": line.product_tmpl_id.id,
                    "product_name": line.product_tmpl_id.display_name,
                    "default_code": line.default_code or "",
                    "last_sale_date": line.last_sale_date,
                    "action_taken": "skipped",
                    "note": line.reason or _("Dry-run candidate"),
                })
                for line in wizard.line_ids
            ],
        })
        return log


class StaleProductCleanupLogLine(models.Model):
    _name = "ninassofts.stale.product.cleanup.log.line"
    _description = "Stale Product Cleanup Log Line"
    _order = "id desc"

    log_id = fields.Many2one(
        comodel_name="ninassofts.stale.product.cleanup.log",
        string="Log",
        required=True,
        ondelete="cascade",
        index=True,
    )
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        ondelete="set null",
        index=True,
    )
    product_name = fields.Char(string="Product Name")
    default_code = fields.Char(string="Internal Reference")
    last_sale_date = fields.Datetime(string="Last Confirmed Sale")
    action_taken = fields.Selection(
        selection=[
            ("archived", "Archived"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        default="skipped",
    )
    note = fields.Char(string="Note")
