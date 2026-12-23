from odoo import api, fields, models


class StaleProductCategoryCleanupLog(models.Model):
    _name = "ninassofts.stale.category.cleanup.log"
    _description = "Stale Product Category Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "category_display_name"

    category_id_snapshot = fields.Integer(
        string="Category ID",
        readonly=True,
        index=True,
    )
    category_display_name = fields.Char(
        string="Category",
        readonly=True,
    )
    category_complete_name = fields.Char(
        string="Complete Name",
        readonly=True,
    )
    action_taken = fields.Selection(
        [
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
        index=True,
    )
    reason = fields.Text(
        string="Reason",
        readonly=True,
    )
    reference_count = fields.Integer(
        string="Reference Count",
        readonly=True,
        help="Number of external references detected during the safety check.",
    )
    reference_details = fields.Text(
        string="Reference Details",
        readonly=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        readonly=True,
        default=lambda self: self.env.user,
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        default=lambda self: self.env.company,
    )

    @api.model
    def action_cron_cleanup(self):
        """Cron entry point: delegate to the wizard's safe cleanup routine."""
        return self.env["ninassofts.stale.category.cleanup.wizard"].action_cron_cleanup()
