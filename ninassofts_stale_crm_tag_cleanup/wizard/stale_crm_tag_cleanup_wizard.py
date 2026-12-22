import base64
import csv
import io
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class NinassoftsStaleCrmTagCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.crm.tag.cleanup.wizard"
    _description = "Stale CRM Tag Cleanup Wizard"

    line_ids = fields.One2many(
        "ninassofts.stale.crm.tag.cleanup.wizard.line",
        "wizard_id",
        string="Tag Lines",
    )
    scanned_count = fields.Integer(string="Scanned Tags", readonly=True)
    candidate_count = fields.Integer(string="Unused Candidates", readonly=True)
    cleaned_count = fields.Integer(string="Cleaned Tags", readonly=True)
    skipped_count = fields.Integer(string="Skipped Tags", readonly=True)
    status_message = fields.Text(string="Status", readonly=True)
    export_file = fields.Binary(string="Export File", readonly=True)
    export_filename = fields.Char(string="Export Filename", readonly=True)

    def _get_tag_active_supported(self):
        """Return True if crm.tag has an 'active' field on this Odoo version."""
        self.ensure_one()
        return "active" in self.env["crm.tag"]._fields

    def _collect_unused_tags(self):
        """Return (all_tags, unused_tags) using a server-side defensive scan."""
        self.ensure_one()
        Tag = self.env["crm.tag"]
        Lead = self.env["crm.lead"].with_context(active_test=False)

        # Defensive: include archived tags if the field exists.
        all_tags = Tag.with_context(active_test=False).search([])
        used_tag_ids = set(Lead.search([("tag_ids", "!=", False)]).mapped("tag_ids").ids)
        unused_tags = all_tags.filtered(lambda tag: tag.id not in used_tag_ids)
        return all_tags, unused_tags

    def _get_lead_count(self, tag):
        """Count linked leads/opportunities for a tag, including archived leads."""
        Lead = self.env["crm.lead"].with_context(active_test=False)
        return Lead.search_count([("tag_ids", "in", tag.id)])

    def _prepare_line_vals(self, tag):
        self.ensure_one()
        lead_count = self._get_lead_count(tag)
        active_supported = self._get_tag_active_supported()
        is_archived = active_supported and not bool(tag.active)
        if lead_count > 0:
            recommended_action = "none"
            note = _("Tag is linked to leads/opportunities.")
            selected = False
        elif active_supported:
            recommended_action = "archive"
            note = _("Unused tag can be archived.") if not is_archived else _("Unused tag is already archived.")
            selected = not is_archived
        else:
            recommended_action = "unlink"
            note = _("Unused tag can be deleted (no active field on crm.tag).")
            selected = True
        return {
            "selected": selected,
            "tag_id": tag.id,
            "tag_name": tag.display_name,
            "tag_color": tag.color if "color" in tag._fields else 0,
            "lead_count": lead_count,
            "recommended_action": recommended_action,
            "action_taken": "none",
            "note": note,
        }

    def action_scan(self):
        self.ensure_one()
        all_tags, unused_tags = self._collect_unused_tags()
        lines_commands = [(5, 0, 0)]
        for tag in unused_tags:
            lines_commands.append((0, 0, self._prepare_line_vals(tag)))

        self.write(
            {
                "line_ids": lines_commands,
                "scanned_count": len(all_tags),
                "candidate_count": len(unused_tags),
                "cleaned_count": 0,
                "skipped_count": 0,
                "status_message": _(
                    "Dry-run completed. Scanned %s tag(s), found %s unused candidate(s).",
                    len(all_tags),
                    len(unused_tags),
                ),
                "export_file": False,
                "export_filename": False,
            }
        )
        self._create_log(
            mode="dry_run",
            scanned_count=len(all_tags),
            candidate_count=len(unused_tags),
            cleaned_count=0,
            skipped_count=0,
            detail=self.status_message,
        )
        return self._action_reload()

    def action_cleanup_selected(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Run a dry-run scan before cleaning up tags."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("Select at least one tag line to clean up."))

        active_supported = self._get_tag_active_supported()
        cleaned = 0
        skipped = 0
        archived = 0
        unlinked = 0
        detail_lines = []

        for line in selected_lines:
            tag = line.tag_id.exists()
            if not tag:
                line.write({"action_taken": "skipped", "note": _("Tag no longer exists.")})
                detail_lines.append(_("%s: skipped (tag no longer exists)", line.tag_name))
                skipped += 1
                continue

            # Server-side recheck: never clean a tag that is linked.
            lead_count = self._get_lead_count(tag)
            line.lead_count = lead_count
            if lead_count > 0:
                line.write(
                    {
                        "action_taken": "skipped",
                        "recommended_action": "none",
                        "note": _("Skipped: tag is linked to %s lead(s)/opportunity(ies).", lead_count),
                    }
                )
                detail_lines.append(_("%s: skipped (linked to %s lead(s))", tag.display_name, lead_count))
                skipped += 1
                continue

            try:
                if active_supported:
                    if tag.active:
                        tag.write({"active": False})
                        line.write({"action_taken": "archived", "note": _("Archived safely.")})
                        detail_lines.append(_("%s: archived", tag.display_name))
                        archived += 1
                        cleaned += 1
                    else:
                        line.write({"action_taken": "skipped", "note": _("Already archived.")})
                        detail_lines.append(_("%s: skipped (already archived)", tag.display_name))
                        skipped += 1
                else:
                    # No active field: unlink only after server-side recheck.
                    tag_name = tag.display_name
                    line.write(
                        {
                            "tag_id": False,
                            "action_taken": "unlinked",
                            "note": _("Deleted safely (unused)."),
                        }
                    )
                    tag.unlink()
                    detail_lines.append(_("%s: deleted", tag_name))
                    unlinked += 1
                    cleaned += 1
            except Exception as exc:
                _logger.warning("Failed to clean CRM tag id=%s name=%s: %s", tag.id, line.tag_name, exc)
                line.write(
                    {
                        "action_taken": "skipped",
                        "note": _("Skipped due to an error: %s", str(exc)[:200]),
                    }
                )
                detail_lines.append(_("%s: skipped (error)", line.tag_name))
                skipped += 1

        if archived and unlinked:
            mode = "mixed"
        elif archived:
            mode = "archive"
        elif unlinked:
            mode = "unlink"
        else:
            mode = "dry_run"

        status = _(
            "Cleanup completed. Cleaned: %s (archived: %s, deleted: %s). Skipped: %s.",
            cleaned,
            archived,
            unlinked,
            skipped,
        )
        self.write(
            {
                "cleaned_count": cleaned,
                "skipped_count": skipped,
                "status_message": status,
                "export_file": False,
                "export_filename": False,
            }
        )
        detail = status + "\n" + "\n".join(detail_lines)
        self._create_log(
            mode=mode,
            scanned_count=self.scanned_count,
            candidate_count=self.candidate_count,
            cleaned_count=cleaned,
            skipped_count=skipped,
            detail=detail,
        )
        _logger.info(
            "Stale CRM Tag Cleanup executed by user_id=%s: cleaned=%s skipped=%s mode=%s",
            self.env.user.id,
            cleaned,
            skipped,
            mode,
        )
        return self._action_reload()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("There is no preview to export. Run a dry-run scan first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Tag ID",
                "Tag Name",
                "Color",
                "Linked Leads/Opportunities",
                "Recommended Action",
                "Action Taken",
                "Selected",
                "Note",
            ]
        )
        for line in self.line_ids:
            writer.writerow(
                [
                    line.tag_id.id or "",
                    line.tag_name or "",
                    line.tag_color or 0,
                    line.lead_count,
                    line.recommended_action or "",
                    line.action_taken or "",
                    "yes" if line.selected else "no",
                    line.note or "",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_crm_tag_cleanup_%s.csv" % fields.Date.context_today(self).strftime("%Y%m%d")
        self.write({"export_file": content, "export_filename": filename})
        return self._action_reload()

    def _create_log(self, mode, scanned_count, candidate_count, cleaned_count, skipped_count, detail):
        self.ensure_one()
        self.env["ninassofts.stale.crm.tag.cleanup.log"].create(
            {
                "name": _("Stale CRM Tag Cleanup"),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": mode,
                "scanned_count": scanned_count,
                "candidate_count": candidate_count,
                "cleaned_count": cleaned_count,
                "skipped_count": skipped_count,
                "detail": detail,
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
        }


class NinassoftsStaleCrmTagCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.crm.tag.cleanup.wizard.line"
    _description = "Stale CRM Tag Cleanup Wizard Line"
    _order = "tag_name asc, id asc"

    wizard_id = fields.Many2one(
        "ninassofts.stale.crm.tag.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Select", default=True)
    tag_id = fields.Many2one(
        "crm.tag",
        string="CRM Tag",
        readonly=True,
        ondelete="set null",
    )
    tag_name = fields.Char(string="Tag Name", readonly=True)
    tag_color = fields.Integer(string="Color", readonly=True)
    lead_count = fields.Integer(string="Linked Leads/Opportunities", readonly=True)
    recommended_action = fields.Selection(
        [
            ("archive", "Archive"),
            ("unlink", "Delete"),
            ("none", "None"),
        ],
        string="Recommended Action",
        readonly=True,
    )
    action_taken = fields.Selection(
        [
            ("none", "Not Processed"),
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
        ],
        string="Action Taken",
        readonly=True,
        default="none",
    )
    note = fields.Char(string="Note", readonly=True)
