from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleLeadCleanupLog(models.Model):
    _name = "ninassofts.stale.lead.cleanup.log"
    _description = "Stale Lead Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "name"

    name = fields.Char(
        string="Reference",
        required=True,
        default=lambda self: _("Stale Lead Cleanup"),
        readonly=True,
    )
    executed_at = fields.Datetime(
        string="Executed At",
        required=True,
        default=fields.Datetime.now,
        readonly=True,
        index=True,
    )
    executed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Executed By",
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="restrict",
    )
    threshold_days = fields.Integer(string="Threshold (Days)", readonly=True)
    date_basis = fields.Selection(
        selection=[
            ("date_last_stage_update", "Last Stage Update"),
            ("create_date", "Create Date"),
            ("write_date", "Last Write Date"),
        ],
        string="Date Basis",
        readonly=True,
    )
    team_id = fields.Many2one(
        comodel_name="crm.team",
        string="Sales Team Filter",
        readonly=True,
        ondelete="set null",
    )
    salesperson_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson Filter",
        readonly=True,
        ondelete="set null",
    )
    stage_id = fields.Many2one(
        comodel_name="crm.stage",
        string="Stage Filter",
        readonly=True,
        ondelete="set null",
    )
    lead_type = fields.Selection(
        selection=[
            ("lead", "Leads"),
            ("opportunity", "Opportunities"),
            ("both", "Leads & Opportunities"),
        ],
        string="Lead Type",
        readonly=True,
    )
    total_found = fields.Integer(string="Leads Found", readonly=True)
    archived_count = fields.Integer(string="Leads Archived", readonly=True)
    status = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("done", "Done"),
            ("error", "Error"),
        ],
        string="Status",
        default="draft",
        readonly=True,
        required=True,
    )
    note = fields.Text(string="Notes", readonly=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        ondelete="restrict",
        index=True,
    )

    @api.model
    def _cron_stale_lead_cleanup(self):
        """Optional cron entry point (disabled by default).

        Uses ir.config_parameter values:
        - ninassofts_stale_lead_cleanup.threshold_days (int, default 90)
        - ninassofts_stale_lead_cleanup.date_basis (default date_last_stage_update)
        The cron archives only active, non-won stale leads. It is intentionally
        conservative and should be reviewed before enabling.

        TODO(20.0): best-effort port from 18.0. Validate on Odoo 20 runtime
        (ir.cron fields, crm.lead fields, config_parameter behavior).
        """
        params = self.env["ir.config_parameter"].sudo()
        threshold_raw = params.get_param("ninassofts_stale_lead_cleanup.threshold_days", "90")
        date_basis = params.get_param(
            "ninassofts_stale_lead_cleanup.date_basis", "date_last_stage_update"
        )
        if date_basis not in ("date_last_stage_update", "create_date", "write_date"):
            date_basis = "date_last_stage_update"
        try:
            threshold_days = int(threshold_raw)
        except (TypeError, ValueError):
            threshold_days = 90
        if threshold_days < 1:
            raise UserError(_("Cron threshold must be at least 1 day."))

        cutoff = fields.Datetime.now() - timedelta(days=threshold_days)
        domain = [
            ("active", "=", True),
            "|",
            ("stage_id", "=", False),
            ("stage_id.is_won", "=", False),
        ]
        candidates = self.env["crm.lead"].search(domain)
        stale = self.env["crm.lead"]
        for lead in candidates:
            ref_date = getattr(lead, date_basis, False) or lead.create_date
            if ref_date and ref_date <= cutoff:
                stale |= lead

        archived_count = 0
        if stale:
            stale.write({"active": False})
            archived_count = len(stale)

        self.create(
            {
                "executed_at": fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "threshold_days": threshold_days,
                "date_basis": date_basis,
                "lead_type": "both",
                "total_found": len(stale),
                "archived_count": archived_count,
                "status": "done",
                "note": _("Cron execution (disabled by default). Archived %s stale lead(s).", archived_count),
                "company_id": self.env.company.id,
            }
        )
