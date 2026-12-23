from odoo import fields, models


class StaleProductAttributeCleanupLog(models.Model):
    _name = "ninassofts.stale.product.attribute.cleanup.log"
    _description = "Stale Product Attribute Cleanup Log"
    _order = "create_date desc, id desc"

    attribute_name = fields.Char(string="Attribute Name", required=True, readonly=True)
    attribute_id_original = fields.Integer(string="Original Attribute ID", readonly=True)
    action_taken = fields.Selection(
        [
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
        ],
        string="Action Taken",
        required=True,
        readonly=True,
    )
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
    )
    cleanup_date = fields.Datetime(
        string="Cleanup Date",
        default=fields.Datetime.now,
        readonly=True,
    )
