# -*- coding: utf-8 -*-
from odoo import _, api, fields, models

# TODO 20.0 (best-effort port from 18.0):
# - Validate _compute_display_name conventions on Odoo 20 (display_name field behavior).
# - Validate res.users/res.company field defaults and ondelete semantics remain unchanged.


class StalePurchaseProductCleanupLog(models.Model):
    _name = "ninassofts.stale.purchase.product.cleanup.log"
    _description = "Stale Purchase Product Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Reference", required=True, default="New", copy=False)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Run By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
        index=True,
    )
    run_date = fields.Datetime(
        string="Run Date",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    cutoff_date = fields.Date(string="Cutoff Date", readonly=True)
    categ_id = fields.Many2one(
        comodel_name="product.category",
        string="Category Filter",
        readonly=True,
        ondelete="set null",
    )
    include_never_purchased = fields.Boolean(
        string="Include Never Purchased",
        readonly=True,
    )
    candidate_count = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    status = fields.Selection(
        selection=[
            ("preview", "Preview"),
            ("done", "Done"),
        ],
        string="Status",
        default="preview",
        required=True,
        readonly=True,
        index=True,
    )
    note = fields.Text(string="Notes", readonly=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="restrict",
    )

    @api.depends("name", "run_date")
    def _compute_display_name(self):
        for rec in self:
            label = rec.name or _("Cleanup")
            if rec.run_date:
                label = "%s (%s)" % (label, fields.Datetime.to_string(rec.run_date))
            rec.display_name = label
