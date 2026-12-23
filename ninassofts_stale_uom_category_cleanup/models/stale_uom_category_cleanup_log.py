from odoo import fields, models


class StaleUomCategoryCleanupLog(models.Model):
    _name = "ninassofts.stale.uom.category.cleanup.log"
    _description = "Stale UoM Category Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "category_name"

    category_name = fields.Char(string="Category Name", required=True, readonly=True)
    category_id_snapshot = fields.Integer(string="Category ID", readonly=True)
    action_taken = fields.Selection(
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
        default="preview",
    )
    reference_summary = fields.Text(string="Reference Summary", readonly=True)
    detail = fields.Text(string="Detail", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        default=lambda self: self.env.company,
        ondelete="restrict",
    )
