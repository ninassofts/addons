import base64
import csv
import io
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

# TODO(Odoo 20.0): Validate on real Odoo 20 runtime:
# - stock.warehouse.orderpoint fields/API (action_archive, write_date behavior, company rules)
# - stock.location domain/usage values
# - menu/action group behavior and settings menu xmlid
# - cron execution context and permissions


class StaleReorderingRuleCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.reordering.rule.cleanup.wizard"
    _description = "Stale Reordering Rule Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Older Than (Days)",
        required=True,
        default=180,
        help="Reordering rules whose last activity (write date or creation date) is older than this number of days are considered stale.",
    )
    include_zero_rules_only = fields.Boolean(
        string="Zero Min/Max Only",
        default=True,
        help="When enabled, only rules with both Min Quantity and Max Quantity set to 0 are included.",
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        help="Optional filter. Leave empty to scan all warehouses.",
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        domain="[('usage', 'in', ('internal', 'view'))]",
        help="Optional filter. Leave empty to scan all locations.",
    )
    categ_id = fields.Many2one(
        "product.category",
        string="Product Category",
        help="Optional filter. Includes child categories.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    line_ids = fields.One2many(
        "ninassofts.stale.reordering.rule.cleanup.wizard.line",
        "wizard_id",
        string="Candidates",
    )
    candidate_count = fields.Integer(string="Candidate Count", compute="_compute_candidate_count")
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    log_id = fields.Many2one(
        "ninassofts.stale.reordering.rule.cleanup.log",
        string="Audit Log",
        readonly=True,
    )

    @api.depends("line_ids")
    def _compute_candidate_count(self):
        for wizard in self:
            wizard.candidate_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))

    def _get_cutoff_datetime(self):
        self.ensure_one()
        return fields.Datetime.now() - timedelta(days=self.threshold_days)

    def _get_orderpoint_domain(self):
        self.ensure_one()
        domain = [
            ("active", "=", True),
            ("company_id", "in", self.company_id.ids),
        ]
        if self.warehouse_id:
            domain.append(("warehouse_id", "=", self.warehouse_id.id))
        if self.location_id:
            domain.append(("location_id", "child_of", self.location_id.id))
        if self.categ_id:
            domain.append(("product_id.categ_id", "child_of", self.categ_id.id))
        if self.include_zero_rules_only:
            domain.extend([("product_min_qty", "=", 0), ("product_max_qty", "=", 0)])
        return domain

    def _get_last_activity(self, orderpoint):
        return orderpoint.write_date or orderpoint.create_date

    def _is_stale_orderpoint(self, orderpoint, cutoff):
        last_activity = self._get_last_activity(orderpoint)
        if not last_activity:
            return False
        return last_activity < cutoff

    def _find_stale_orderpoints(self):
        self.ensure_one()
        cutoff = self._get_cutoff_datetime()
        orderpoints = self.env["stock.warehouse.orderpoint"].search(self._get_orderpoint_domain())
        stale = orderpoints.filtered(lambda op: self._is_stale_orderpoint(op, cutoff))
        return stale, cutoff

    def _prepare_line_vals(self, orderpoint):
        last_activity = self._get_last_activity(orderpoint)
        return {
            "selected": True,
            "orderpoint_id": orderpoint.id,
            "product_id": orderpoint.product_id.id,
            "warehouse_id": orderpoint.warehouse_id.id,
            "location_id": orderpoint.location_id.id,
            "product_min_qty": orderpoint.product_min_qty,
            "product_max_qty": orderpoint.product_max_qty,
            "last_activity_date": last_activity,
            "reason": _("Older than %s days") % self.threshold_days,
        }

    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()
        stale_orderpoints, cutoff = self._find_stale_orderpoints()
        self.line_ids = [Command.clear()]
        lines_vals = [self._prepare_line_vals(op) for op in stale_orderpoints]
        if lines_vals:
            self.line_ids = [Command.create(vals) for vals in lines_vals]
        log = self._create_log(
            stale_orderpoints=stale_orderpoints,
            archived_orderpoints=self.env["stock.warehouse.orderpoint"],
            action="preview",
            note=_("Dry-run preview generated. %s candidate(s) found (cutoff: %s).")
            % (len(stale_orderpoints), fields.Datetime.to_string(cutoff)),
        )
        self.log_id = log.id
        return self._reload_action()

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(_("Only system administrators can run the stale reordering rule cleanup."))

    def _prepare_log_line_vals(self, orderpoint, action_taken, message):
        last_activity = self._get_last_activity(orderpoint)
        return {
            "orderpoint_id": orderpoint.id,
            "orderpoint_display": orderpoint.display_name,
            "product_id": orderpoint.product_id.id,
            "warehouse_id": orderpoint.warehouse_id.id,
            "location_id": orderpoint.location_id.id,
            "product_min_qty": orderpoint.product_min_qty,
            "product_max_qty": orderpoint.product_max_qty,
            "last_activity_date": last_activity,
            "action_taken": action_taken,
            "message": message,
        }

    def _create_log(self, stale_orderpoints, archived_orderpoints, action, note):
        self.ensure_one()
        line_commands = []
        archived_ids = set(archived_orderpoints.ids)
        logged_ids = set()
        for orderpoint in stale_orderpoints:
            logged_ids.add(orderpoint.id)
            if orderpoint.id in archived_ids:
                action_taken = "archived"
                message = _("Archived by cleanup wizard.")
            elif action == "archive":
                message = _("Not selected for archiving.")
                action_taken = "skipped"
            else:
                action_taken = "candidate"
                message = _("Preview only; no change applied.")
            line_commands.append(Command.create(self._prepare_log_line_vals(orderpoint, action_taken, message)))
        # Include selected lines that were skipped during server-side recheck.
        if action == "archive":
            selected_not_stale = self.line_ids.filtered(
                lambda l: l.selected and l.orderpoint_id and l.orderpoint_id.id not in logged_ids
            )
            for line in selected_not_stale:
                orderpoint = line.orderpoint_id.exists()
                if not orderpoint:
                    continue
                line_commands.append(
                    Command.create(
                        self._prepare_log_line_vals(
                            orderpoint,
                            "skipped",
                            _("Skipped during server-side recheck (no longer stale/active or outside filters)."),
                        )
                    )
                )
        log = self.env["ninassofts.stale.reordering.rule.cleanup.log"].create(
            {
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "threshold_days": self.threshold_days,
                "warehouse_id": self.warehouse_id.id or False,
                "location_id": self.location_id.id or False,
                "categ_id": self.categ_id.id or False,
                "include_zero_rules_only": self.include_zero_rules_only,
                "candidate_count": len(stale_orderpoints),
                "archived_count": len(archived_orderpoints),
                "company_id": self.company_id.id,
                "note": note,
                "line_ids": line_commands,
            }
        )
        return log

    def action_archive_selected(self):
        self.ensure_one()
        self._check_admin_access()
        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.orderpoint_id)
        if not selected_lines:
            raise UserError(_("Please select at least one reordering rule to archive."))

        stale_orderpoints, cutoff = self._find_stale_orderpoints()
        stale_ids = set(stale_orderpoints.ids)
        to_archive = self.env["stock.warehouse.orderpoint"]
        skipped_not_stale = self.env["stock.warehouse.orderpoint"]
        for line in selected_lines:
            orderpoint = line.orderpoint_id.exists()
            if not orderpoint:
                continue
            # Server-side recheck: still active and still stale under current filters.
            if orderpoint.id in stale_ids and orderpoint.active:
                to_archive |= orderpoint
            else:
                skipped_not_stale |= orderpoint

        if to_archive:
            # Archive only the server-side validated set.
            to_archive.action_archive()

        log = self._create_log(
            stale_orderpoints=stale_orderpoints,
            archived_orderpoints=to_archive,
            action="archive",
            note=_(
                "Archive executed. Selected: %s, archived: %s, skipped by recheck: %s (cutoff: %s)."
            )
            % (len(selected_lines), len(to_archive), len(skipped_not_stale), fields.Datetime.to_string(cutoff)),
        )
        self.log_id = log.id

        # Refresh preview lines to reflect current state.
        remaining = stale_orderpoints.filtered(lambda op: op.active)
        self.line_ids = [Command.clear()]
        if remaining:
            self.line_ids = [Command.create(self._prepare_line_vals(op)) for op in remaining]

        message = _("%s rule(s) archived, %s skipped by server-side recheck.") % (
            len(to_archive),
            len(skipped_not_stale),
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale Reordering Rule Cleanup"),
                "message": message,
                "type": "success" if to_archive else "warning",
                "sticky": False,
                "next": self._reload_action(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("There is no candidate line to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Orderpoint ID",
                "Product",
                "Warehouse",
                "Location",
                "Min Qty",
                "Max Qty",
                "Last Activity",
                "Selected",
                "Reason",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.orderpoint_id.id or "",
                    line.product_id.display_name or "",
                    line.warehouse_id.display_name or "",
                    line.location_id.display_name or "",
                    line.product_min_qty,
                    line.product_max_qty,
                    fields.Datetime.to_string(line.last_activity_date) if line.last_activity_date else "",
                    "yes" if line.selected else "no",
                    line.reason or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_reordering_rules_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write({"csv_file": content, "csv_filename": filename})
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true"
            % (self._name, self.id),
            "target": "self",
        }

    def _reload_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": _("Stale Reordering Rule Cleanup"),
        }

    @api.model
    def _cron_cleanup_stale_reordering_rules(self, threshold_days=180, include_zero_rules_only=True):
        """Optional cron (disabled by default). Archives stale rules using safe defaults."""
        if not self.env.user.has_group("base.group_system"):
            # Cron runs as configured user; still guard.
            return False
        wizard = self.create(
            {
                "threshold_days": threshold_days,
                "include_zero_rules_only": include_zero_rules_only,
                "company_id": self.env.company.id,
            }
        )
        stale_orderpoints, cutoff = wizard._find_stale_orderpoints()
        if not stale_orderpoints:
            wizard._create_log(
                stale_orderpoints=stale_orderpoints,
                archived_orderpoints=self.env["stock.warehouse.orderpoint"],
                action="archive",
                note=_("Cron executed: no stale reordering rule found (cutoff: %s).")
                % fields.Datetime.to_string(cutoff),
            )
            return True
        stale_orderpoints.action_archive()
        wizard._create_log(
            stale_orderpoints=stale_orderpoints,
            archived_orderpoints=stale_orderpoints,
            action="archive",
            note=_("Cron executed: archived %s stale reordering rule(s) (cutoff: %s).")
            % (len(stale_orderpoints), fields.Datetime.to_string(cutoff)),
        )
        return True


class StaleReorderingRuleCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.reordering.rule.cleanup.wizard.line"
    _description = "Stale Reordering Rule Cleanup Wizard Line"
    _order = "last_activity_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.reordering.rule.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(string="Select", default=True)
    orderpoint_id = fields.Many2one(
        "stock.warehouse.orderpoint",
        string="Reordering Rule",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Product",
        readonly=True,
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        readonly=True,
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Location",
        readonly=True,
    )
    product_min_qty = fields.Float(string="Min", readonly=True)
    product_max_qty = fields.Float(string="Max", readonly=True)
    last_activity_date = fields.Datetime(string="Last Activity", readonly=True)
    reason = fields.Char(string="Reason", readonly=True)
