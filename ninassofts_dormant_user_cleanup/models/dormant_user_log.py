from odoo import _, api, fields, models


class NinassoftsDormantUserLog(models.Model):
    _name = "ninassofts.dormant.user.log"
    _description = "Dormant User Archive Log"
    _order = "executed_at desc, id desc"
    _rec_name = "name"

    name = fields.Char(
        string="Name",
        required=True,
        readonly=True,
        default=lambda self: _("Dormant user archive"),
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
        index=True,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        required=True,
        readonly=True,
        ondelete="set null",
        default=lambda self: self.env.user,
    )
    mode = fields.Selection(
        selection=[
            ("manual", "Manual"),
            ("cron", "Cron"),
        ],
        string="Mode",
        required=True,
        readonly=True,
        default="manual",
    )
    threshold_days = fields.Integer(
        string="Threshold (Days)",
        readonly=True,
    )
    candidate_count = fields.Integer(
        string="Candidates",
        readonly=True,
    )
    archived_count = fields.Integer(
        string="Archived",
        readonly=True,
    )
    skipped_count = fields.Integer(
        string="Skipped / Protected",
        readonly=True,
    )
    archived_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="ninassofts_dormant_log_user_rel",
        column1="log_id",
        column2="user_id",
        string="Archived Users",
        readonly=True,
    )
    archived_logins = fields.Text(
        string="Archived Logins Snapshot",
        readonly=True,
        help="Durable audit snapshot (id:login) kept even if user records change later.",
    )
    notes = fields.Text(
        string="Notes",
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
        default=lambda self: self.env.company,
        ondelete="set null",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("Dormant user archive"):
                executed_at = vals.get("executed_at") or fields.Datetime.now()
                mode = vals.get("mode", "manual")
                label = _("Manual") if mode == "manual" else _("Cron")
                vals["name"] = _("Dormant user archive (%s) - %s") % (label, executed_at)
        return super().create(vals_list)
