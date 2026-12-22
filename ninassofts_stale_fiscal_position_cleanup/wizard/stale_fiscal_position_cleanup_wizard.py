# -*- coding: utf-8 -*-
import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleFiscalPositionCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.fiscal.position.cleanup.wizard"
    _description = "Stale Fiscal Position Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Inactive Since (Days)",
        required=True,
        default=365,
        help=(
            "Fiscal positions whose last posted journal entry using them is older than this "
            "number of days are considered stale. If 'Include Never Used' is enabled, "
            "active fiscal positions with no posted journal entry are also included."
        ),
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        help="Limit the preview to fiscal positions belonging to this company. "
        "Leave empty to scan all companies.",
    )
    include_shared_positions = fields.Boolean(
        string="Include Shared Positions (No Company)",
        default=False,
        help=(
            "When a company filter is set, also include fiscal positions with no company. "
            "Disabled by default to avoid archiving shared positions by accident."
        ),
    )
    include_never_used = fields.Boolean(
        string="Include Never Used Positions",
        default=True,
        help="Include active fiscal positions that have never been used on a posted journal entry.",
    )
    line_ids = fields.One2many(
        "ninassofts.stale.fiscal.position.cleanup.wizard.line",
        "wizard_id",
        string="Preview Lines",
    )
    preview_count = fields.Integer(
        string="Preview Count",
        compute="_compute_preview_count",
    )
    state = fields.Selection(
        selection=[("draft", "Draft"), ("preview", "Preview")],
        default="draft",
        required=True,
    )

    @api.depends("line_ids")
    def _compute_preview_count(self):
        for wizard in self:
            wizard.preview_count = len(wizard.line_ids)

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for wizard in self:
            if wizard.threshold_days < 1:
                raise UserError(_("The threshold must be at least 1 day."))
            if wizard.threshold_days > 36500:
                raise UserError(
                    _("The threshold is too large. Please use a value up to 36500 days.")
                )

    def _check_admin_access(self):
        if not self.env.user.has_group("base.group_system"):
            raise UserError(
                _("Only system administrators can run stale fiscal position cleanup.")
            )

    def _get_cutoff_date(self):
        self.ensure_one()
        return fields.Date.subtract(fields.Date.context_today(self), days=self.threshold_days)

    def _get_position_domain(self):
        self.ensure_one()
        domain = [("active", "=", True)]
        if self.company_id:
            if self.include_shared_positions:
                domain = [
                    *domain,
                    "|",
                    ("company_id", "=", self.company_id.id),
                    ("company_id", "=", False),
                ]
            else:
                domain.append(("company_id", "=", self.company_id.id))
        return domain

    def _get_last_posted_move_date(self, fiscal_position):
        """Return the most recent posted move date using this fiscal position, or False.

        Conservative check: any posted account.move referencing the fiscal position
        is considered usage. Prefers invoice_date, falls back to accounting date.
        """
        self.ensure_one()
        move = self.env["account.move"].search(
            [
                ("fiscal_position_id", "=", fiscal_position.id),
                ("state", "=", "posted"),
            ],
            order="invoice_date desc, date desc, id desc",
            limit=1,
        )
        if not move:
            return False
        return move.invoice_date or move.date or False

    def _is_position_stale(self, fiscal_position):
        """Return (is_stale, last_used_date, reason)."""
        self.ensure_one()
        last_used = self._get_last_posted_move_date(fiscal_position)
        cutoff = self._get_cutoff_date()
        if not last_used:
            if self.include_never_used:
                return True, False, _("Never used on a posted journal entry")
            return False, False, _("Never used (excluded by filter)")
        if last_used < cutoff:
            return True, last_used, _("Last posted use is older than the threshold")
        return False, last_used, _("Recently used on a posted journal entry")

    def _build_preview_lines(self):
        self.ensure_one()
        positions = self.env["account.fiscal.position"].search(
            self._get_position_domain(), order="name asc, id asc"
        )
        lines = []
        for position in positions:
            is_stale, last_used, reason = self._is_position_stale(position)
            if not is_stale:
                continue
            lines.append(
                {
                    "position_id": position.id,
                    "position_name": position.name,
                    "company_id": position.company_id.id if position.company_id else False,
                    "last_used_date": last_used,
                    "reason": reason,
                    "selected": True,
                }
            )
        return positions, lines

    def action_preview(self):
        self.ensure_one()
        self._check_admin_access()
        _all_candidates, line_vals = self._build_preview_lines()
        self.line_ids = [(5, 0, 0)] + [(0, 0, vals) for vals in line_vals]
        self.state = "preview"
        self._create_log(
            action_type="preview",
            positions_found=len(line_vals),
            positions_archived=0,
            detail=self._preview_detail(line_vals),
        )
        return self._action_reload()

    def _preview_detail(self, line_vals):
        self.ensure_one()
        cutoff = self._get_cutoff_date()
        header = [
            "Dry-run preview (no archive performed).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(cutoff),
            "Company filter: %s"
            % (self.company_id.display_name if self.company_id else "All companies"),
            "Include shared positions: %s"
            % ("Yes" if self.include_shared_positions else "No"),
            "Include never used positions: %s"
            % ("Yes" if self.include_never_used else "No"),
            "Candidates found: %s" % len(line_vals),
        ]
        for vals in line_vals[:100]:
            header.append(
                "- [%s] %s (company_id=%s, last_used=%s)"
                % (
                    vals["position_id"],
                    vals["position_name"],
                    vals["company_id"] or "shared",
                    fields.Date.to_string(vals["last_used_date"])
                    if vals["last_used_date"]
                    else "never",
                )
            )
        if len(line_vals) > 100:
            header.append("... (%s more)" % (len(line_vals) - 100))
        return "\n".join(header)

    def _recheck_position_is_safe(self, fiscal_position):
        """Server-side recheck before archiving. Returns (safe_bool, reason)."""
        self.ensure_one()
        if not fiscal_position.exists():
            return False, _("Fiscal position no longer exists.")
        if not fiscal_position.active:
            return False, _("Fiscal position is already archived.")
        # Company scope recheck
        if self.company_id:
            if self.include_shared_positions:
                if fiscal_position.company_id and fiscal_position.company_id != self.company_id:
                    return False, _("Fiscal position company is outside the selected scope.")
            else:
                if fiscal_position.company_id != self.company_id:
                    return False, _("Fiscal position company is outside the selected scope.")
        # Usage/staleness recheck
        is_stale, last_used, reason = self._is_position_stale(fiscal_position)
        if not is_stale:
            if last_used:
                return False, _(
                    "Fiscal position was used recently on a posted journal entry "
                    "(last used: %s)."
                ) % fields.Date.to_string(last_used)
            return False, _(
                "Fiscal position is not eligible (never-used filter disabled or state changed)."
            )
        return True, reason

    def action_archive_selected(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines found. Run Preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.position_id)
        if not selected_lines:
            raise UserError(_("No fiscal positions selected for archive."))

        archived = self.env["account.fiscal.position"].browse()
        skipped_details = []
        for line in selected_lines:
            position = line.position_id
            safe, reason = self._recheck_position_is_safe(position)
            if not safe:
                skipped_details.append(
                    "[%s] %s: %s" % (position.id, position.display_name, reason)
                )
                continue
            # Final conservative write: archive only the active flag.
            position.write({"active": False})
            archived |= position

        detail = [
            "Archive action completed (server-side recheck applied).",
            "Threshold days: %s" % self.threshold_days,
            "Cutoff date: %s" % fields.Date.to_string(self._get_cutoff_date()),
            "Company filter: %s"
            % (self.company_id.display_name if self.company_id else "All companies"),
            "Include shared positions: %s"
            % ("Yes" if self.include_shared_positions else "No"),
            "Include never used positions: %s"
            % ("Yes" if self.include_never_used else "No"),
            "Selected: %s" % len(selected_lines),
            "Archived: %s" % len(archived),
            "Skipped: %s" % len(skipped_details),
        ]
        if archived:
            detail.append("Archived fiscal positions:")
            for position in archived:
                detail.append("- [%s] %s" % (position.id, position.display_name))
        if skipped_details:
            detail.append("Skipped fiscal positions:")
            detail.extend("- %s" % msg for msg in skipped_details)

        self._create_log(
            action_type="archive",
            positions_found=len(self.line_ids),
            positions_archived=len(archived),
            detail="\n".join(detail),
        )

        # Refresh preview lines to reflect actual state.
        remaining = self.line_ids.filtered(lambda l: l.position_id.active)
        removed = self.line_ids - remaining
        if removed:
            removed.unlink()
        for line in remaining:
            safe, reason = self._recheck_position_is_safe(line.position_id)
            line.selected = bool(safe)
            line.reason = reason

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stale fiscal position cleanup"),
                "message": _(
                    "Archived %(archived)s fiscal position(s). Skipped %(skipped)s position(s).",
                    archived=len(archived),
                    skipped=len(skipped_details),
                ),
                "type": "warning" if skipped_details else "success",
                "sticky": bool(skipped_details),
                "next": self._action_reload(),
            },
        }

    def action_export_csv(self):
        self.ensure_one()
        self._check_admin_access()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Fiscal Position ID",
                "Fiscal Position Name",
                "Company",
                "Last Posted Move Date",
                "Selected",
                "Reason",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.position_id.id if line.position_id else "",
                    line.position_name or "",
                    line.company_id.display_name if line.company_id else "",
                    fields.Date.to_string(line.last_used_date) if line.last_used_date else "",
                    "yes" if line.selected else "no",
                    line.reason or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_fiscal_positions_preview_%s.csv" % fields.Date.to_string(
            fields.Date.context_today(self)
        )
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

    def _create_log(self, action_type, positions_found, positions_archived, detail):
        self.ensure_one()
        self.env["ninassofts.stale.fiscal.position.cleanup.log"].create(
            {
                "name": "Stale Fiscal Position Cleanup",
                "action_type": action_type,
                "threshold_days": self.threshold_days,
                "company_id": self.company_id.id if self.company_id else False,
                "include_never_used": self.include_never_used,
                "include_shared_positions": self.include_shared_positions,
                "positions_found": positions_found,
                "positions_archived": positions_archived,
                "detail": detail,
                "user_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
            }
        )

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": dict(self.env.context),
        }


class StaleFiscalPositionCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.fiscal.position.cleanup.wizard.line"
    _description = "Stale Fiscal Position Cleanup Wizard Line"
    _order = "last_used_date asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.fiscal.position.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    position_id = fields.Many2one(
        "account.fiscal.position",
        string="Fiscal Position",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    position_name = fields.Char(string="Fiscal Position Name", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
    )
    last_used_date = fields.Date(string="Last Posted Use", readonly=True)
    reason = fields.Char(string="Reason / Status", readonly=True)
    selected = fields.Boolean(string="Archive", default=True)
