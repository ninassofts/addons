from odoo import fields, models


class StaleBankCleanupLog(models.Model):
    _name = "ninassofts.stale.bank.cleanup.log"
    _description = "Stale Bank Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "display_label"

    display_label = fields.Char(string="Label", compute="_compute_display_label")
    bank_id = fields.Many2one(
        "res.bank",
        string="Bank",
        ondelete="set null",
        index=True,
        readonly=True,
    )
    bank_name = fields.Char(string="Bank Name", readonly=True)
    bank_bic = fields.Char(string="BIC/SWIFT", readonly=True)
    action_taken = fields.Selection(
        [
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
    linked_count = fields.Integer(string="Linked Records", readonly=True)
    run_at = fields.Datetime(
        string="Run At",
        default=fields.Datetime.now,
        required=True,
        readonly=True,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Run By",
        default=lambda self: self.env.user,
        required=True,
        readonly=True,
        ondelete="restrict",
    )

    def _compute_display_label(self):
        for record in self:
            name = record.bank_name or (record.bank_id.display_name if record.bank_id else "")
            record.display_label = name or "#%s" % record.id
