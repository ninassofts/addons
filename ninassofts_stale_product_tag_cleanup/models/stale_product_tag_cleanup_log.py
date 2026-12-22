from odoo import fields, models


class StaleProductTagCleanupLog(models.Model):
    _name = "ninassofts.stale.product.tag.cleanup.log"
    _description = "Stale Product Tag Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="Stale Product Tag Cleanup")
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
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
    mode = fields.Selection(
        selection=[
            ("dry_run", "Dry Run"),
            ("cleanup", "Cleanup"),
            ("cron", "Cron"),
        ],
        required=True,
        default="dry_run",
        readonly=True,
    )
    name_filter = fields.Char(readonly=True)
    total_found = fields.Integer(readonly=True)
    total_cleaned = fields.Integer(readonly=True)
    total_skipped = fields.Integer(readonly=True)
    detail = fields.Text(string="Details", readonly=True)
