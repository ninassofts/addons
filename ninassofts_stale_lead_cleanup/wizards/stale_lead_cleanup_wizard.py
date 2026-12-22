import base64
import csv
import io
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime


class StaleLeadCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.lead.cleanup.wizard"
    _description = "Stale Lead Cleanup Wizard"

    # TODO(20.0): best-effort port from 18.0. Validate on Odoo 20 runtime:
    # - ir.actions.act_window._for_xml_id signature/availability
    # - crm.lead fields (date_last_stage_update, type, stage_id.is_won)
    # - format_datetime import path (odoo.tools)

    threshold_days = fields.Integer(
        string="Older Than (Days)",
        default=90,
        required=True,
        help="Leads whose reference date is older than this number of days are considered stale.",
    )
    date_basis = fields.Selection(
        selection=[
            ("date_last_stage_update", "Last Stage Update"),
            ("create_date", "Create Date"),
            ("write_date", "Last Write Date"),
        ],
        string="Date Basis",
        required=True,
        default="date_last_stage_update",
        help="Date used to compute staleness. If the selected date is empty, Create Date is used as fallback.",
    )
    team_id = fields.Many2one(
        comodel_name="crm.team",
        string="Sales Team",
        ondelete="set null",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        ondelete="set null",
        domain=[("share", "=", False)],
    )
    stage_id = fields.Many2one(
        comodel_name="crm.stage",
        string="Stage",
        ondelete="set null",
    )
    lead_type = fields.Selection(
        selection=[
            ("both", "Leads & Opportunities"),
            ("lead", "Leads"),
            ("opportunity", "Opportunities"),
        ],
        string="Type",
        required=True,
        default="both",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.lead.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    total_found = fields.Integer(string="Found", compute="_compute_totals")
    total_selected = fields.Integer(string="Selected", compute="_compute_totals")
    preview_done = fields.Boolean(string="Preview Done", default=False)
    warning_message = fields.Char(string="Warning", readonly=True)

    @api.depends("line_ids", "line_ids.selected")
    def _compute_totals(self):
        for wizard in self:
            wizard.total_found = len(wizard.line_ids)
            wizard.total_selected = len(wizard.line_ids.filtered("selected"))

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))

    def _get_reference_date(self, lead):
        self.ensure_one()
        value = getattr(lead, self.date_basis, False) if self.date_basis else False
        if not value:
            value = lead.create_date
        return value

    def _get_stale_domain(self):
        self.ensure_one()
        domain = [("active", "=", True)]
        # Never touch won leads. A lead is considered won when its stage is won.
        domain += ["|", ("stage_id", "=", False), ("stage_id.is_won", "=", False)]
        if self.team_id:
            domain.append(("team_id", "=", self.team_id.id))
        if self.user_id:
            domain.append(("user_id", "=", self.user_id.id))
        if self.stage_id:
            domain.append(("stage_id", "=", self.stage_id.id))
        if self.lead_type in ("lead", "opportunity"):
            domain.append(("type", "=", self.lead_type))
        return domain

    def _get_stale_leads(self):
        self.ensure_one()
        if self.threshold_days < 1:
            raise UserError(_("The threshold must be at least 1 day."))
        cutoff = fields.Datetime.now() - timedelta(days=self.threshold_days)
        domain = self._get_stale_domain()
        # Limit to avoid accidental heavy loads in preview; admin can refine filters.
        candidates = self.env["crm.lead"].search(domain, limit=5000, order="create_date asc")
        stale = self.env["crm.lead"]
        for lead in candidates:
            ref_date = self._get_reference_date(lead)
            if ref_date and ref_date <= cutoff:
                stale |= lead
        return stale, len(candidates)

    def action_preview(self):
        self.ensure_one()
        stale_leads, candidate_count = self._get_stale_leads()
        warning = False
        if candidate_count >= 5000:
            warning = _(
                "The preview was limited to 5000 candidate leads. Refine filters to review all records."
            )
        lines = [fields.Command.clear()]
        for lead in stale_leads:
            ref_date = self._get_reference_date(lead)
            age_days = 0
            if ref_date:
                delta = fields.Datetime.now() - ref_date
                age_days = max(delta.days, 0)
            lines.append(
                fields.Command.create(
                    {
                        "lead_id": lead.id,
                        "selected": True,
                        "lead_name": lead.name or "",
                        "partner_id": lead.partner_id.id if lead.partner_id else False,
                        "team_id": lead.team_id.id if lead.team_id else False,
                        "user_id": lead.user_id.id if lead.user_id else False,
                        "stage_id": lead.stage_id.id if lead.stage_id else False,
                        "lead_type": lead.type or False,
                        "create_date_lead": lead.create_date,
                        "date_last_stage_update": lead.date_last_stage_update,
                        "age_days": age_days,
                        "company_id": lead.company_id.id if lead.company_id else False,
                    }
                )
            )
        self.write({"line_ids": lines, "preview_done": True, "warning_message": warning})
        return self._action_reopen()

    def _get_selected_leads(self):
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.lead_id)
        return selected_lines.mapped("lead_id")

    def _is_lead_eligible_for_archive(self, lead, cutoff):
        """Server-side safety check: only archive active, non-won, stale leads."""
        if not lead.exists() or not lead.active:
            return False
        if lead.stage_id and lead.stage_id.is_won:
            return False
        ref_date = self._get_reference_date(lead)
        if not ref_date or ref_date > cutoff:
            return False
        # Respect current filters as a defensive measure.
        if self.team_id and lead.team_id != self.team_id:
            return False
        if self.user_id and lead.user_id != self.user_id:
            return False
        if self.stage_id and lead.stage_id != self.stage_id:
            return False
        if self.lead_type in ("lead", "opportunity") and lead.type != self.lead_type:
            return False
        return True

    def action_archive_selected(self):
        self.ensure_one()
        if not self.preview_done:
            raise UserError(_("Please run Preview first."))
        leads = self._get_selected_leads()
        if not leads:
            raise UserError(_("No leads selected for archiving."))

        cutoff = fields.Datetime.now() - timedelta(days=self.threshold_days)
        eligible = leads.filtered(lambda lead: self._is_lead_eligible_for_archive(lead, cutoff))
        skipped = leads - eligible

        archived_count = 0
        if eligible:
            # Archive is reversible (active=False). Server-side recheck done above.
            eligible.write({"active": False})
            archived_count = len(eligible)

        note_parts = [
            _("Preview found %s stale lead(s).", len(self.line_ids)),
            _("Selected: %s.", len(leads)),
            _("Archived: %s.", archived_count),
            _("Skipped (not eligible at execution time): %s.", len(skipped)),
        ]
        if skipped:
            note_parts.append(
                _("Skipped IDs: %s", ", ".join(str(lead_id) for lead_id in skipped.ids[:50]))
            )

        self.env["ninassofts.stale.lead.cleanup.log"].create(
            {
                "executed_at": fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "threshold_days": self.threshold_days,
                "date_basis": self.date_basis,
                "team_id": self.team_id.id if self.team_id else False,
                "salesperson_id": self.user_id.id if self.user_id else False,
                "stage_id": self.stage_id.id if self.stage_id else False,
                "lead_type": self.lead_type,
                "total_found": len(self.line_ids),
                "archived_count": archived_count,
                "status": "done",
                "note": "\n".join(note_parts),
                "company_id": self.env.company.id,
            }
        )

        # Refresh preview to reflect current state.
        return self.action_preview()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview data to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Lead ID",
                "Name",
                "Type",
                "Partner",
                "Sales Team",
                "Salesperson",
                "Stage",
                "Create Date",
                "Last Stage Update",
                "Age (Days)",
                "Selected",
                "Company",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.lead_id.id if line.lead_id else "",
                    line.lead_name or "",
                    line.lead_type or "",
                    line.partner_id.display_name if line.partner_id else "",
                    line.team_id.display_name if line.team_id else "",
                    line.user_id.display_name if line.user_id else "",
                    line.stage_id.display_name if line.stage_id else "",
                    format_datetime(self.env, line.create_date_lead) if line.create_date_lead else "",
                    format_datetime(self.env, line.date_last_stage_update)
                    if line.date_last_stage_update
                    else "",
                    line.age_days,
                    "yes" if line.selected else "no",
                    line.company_id.display_name if line.company_id else "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_leads_preview_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        attachment = self.env["ir.attachment"].create(
            {
                "name": filename,
                "type": "binary",
                "datas": content,
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "text/csv",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % attachment.id,
            "target": "self",
        }

    def _action_reopen(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ninassofts_stale_lead_cleanup.action_stale_lead_cleanup_wizard"
        )
        action["res_id"] = self.id
        action["target"] = "new"
        return action


class StaleLeadCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.lead.cleanup.wizard.line"
    _description = "Stale Lead Cleanup Wizard Line"
    _order = "age_days desc, id desc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.lead.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    lead_id = fields.Many2one(
        comodel_name="crm.lead",
        string="Lead/Opportunity",
        required=True,
        ondelete="cascade",
        readonly=True,
    )
    selected = fields.Boolean(string="Archive", default=True)
    lead_name = fields.Char(string="Name", readonly=True)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        readonly=True,
        ondelete="set null",
    )
    team_id = fields.Many2one(
        comodel_name="crm.team",
        string="Sales Team",
        readonly=True,
        ondelete="set null",
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        readonly=True,
        ondelete="set null",
    )
    stage_id = fields.Many2one(
        comodel_name="crm.stage",
        string="Stage",
        readonly=True,
        ondelete="set null",
    )
    lead_type = fields.Selection(
        selection=[("lead", "Lead"), ("opportunity", "Opportunity")],
        string="Type",
        readonly=True,
    )
    create_date_lead = fields.Datetime(string="Created On", readonly=True)
    date_last_stage_update = fields.Datetime(string="Last Stage Update", readonly=True)
    age_days = fields.Integer(string="Age (Days)", readonly=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
    )
