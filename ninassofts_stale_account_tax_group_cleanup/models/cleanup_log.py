from odoo import fields, models


class StaleAccountTaxGroupCleanupLog(models.Model):
    _name = "ninassofts.stale.account.tax.group.cleanup.log"
    _description = "Stale Account Tax Group Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "tax_group_name"

    tax_group_name = fields.Char(string="Tax Group Name", required=True, readonly=True)
    tax_group_id = fields.Many2one(
        "account.tax.group",
        string="Tax Group",
        readonly=True,
        ondelete="set null",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
        index=True,
    )
    action = fields.Selection(
        [
            ("preview", "Preview"),
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        readonly=True,
        index=True,
    )
    reason = fields.Char(string="Reason", readonly=True)
    details = fields.Text(string="Details", readonly=True)
    dry_run = fields.Boolean(string="Dry Run", readonly=True, default=False)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="set null",
    )
    run_at = fields.Datetime(
        string="Run At",
        readonly=True,
        default=fields.Datetime.now,
    )
