from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    purchase_approval_enabled = fields.Boolean(
        related="company_id.purchase_approval_enabled",
        readonly=False,
    )
    purchase_approval_amount_limit = fields.Monetary(
        related="company_id.purchase_approval_amount_limit",
        readonly=False,
        currency_field="currency_id",
    )
