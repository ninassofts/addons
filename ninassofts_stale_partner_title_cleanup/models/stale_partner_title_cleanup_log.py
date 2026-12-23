import csv
import io
import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class StalePartnerTitleCleanupLog(models.Model):
    _name = "ninassofts.stale.partner.title.cleanup.log"
    _description = "Stale Partner Title Cleanup Log"
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="Summary",
        required=True,
        readonly=True,
        default=lambda self: _("Stale Partner Title Cleanup"),
    )
    user_id = fields.Many2one(
        "res.users",
        string="Executed By",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        index=True,
    )
    action_mode = fields.Selection(
        [
            ("scan", "Dry Run Scan"),
            ("cleanup", "Cleanup"),
            ("export", "CSV Export"),
            ("cron", "Scheduled Cleanup"),
        ],
        string="Action",
        required=True,
        readonly=True,
        default="scan",
        index=True,
    )
    candidate_count = fields.Integer(string="Candidates", readonly=True)
    archived_count = fields.Integer(string="Archived", readonly=True)
    deleted_count = fields.Integer(string="Deleted", readonly=True)
    skipped_count = fields.Integer(string="Skipped", readonly=True)
    error_count = fields.Integer(string="Errors", readonly=True)
    detail = fields.Text(string="Details", readonly=True)

    @api.model
    def _get_title_reference_fields(self):
        """Return stored Many2one fields referencing res.partner.title.

        Defensive: scan the registry so custom modules adding references are also
        considered. Transient and abstract models are excluded.
        """
        result = []
        title_model_name = "res.partner.title"
        if title_model_name not in self.env.registry:
            return result
        for model_name, model in self.env.registry.items():
            if model._transient or model._abstract:
                continue
            if model_name == title_model_name:
                continue
            for field_name, field in model._fields.items():
                if (
                    field.type == "many2one"
                    and getattr(field, "comodel_name", None) == title_model_name
                    and field.store
                ):
                    result.append((model_name, field_name))
        return sorted(set(result))

    @api.model
    def _count_references_by_title(self, title_ids):
        """Count linked records per title id across all stored M2O references."""
        counts = {title_id: 0 for title_id in title_ids}
        if not title_ids:
            return counts
        for model_name, field_name in self._get_title_reference_fields():
            model = self.env.get(model_name)
            if model is None:
                continue
            try:
                rows = model.sudo().search_read(
                    [(field_name, "in", list(title_ids))],
                    [field_name],
                )
            except Exception:
                _logger.warning(
                    "Stale partner title cleanup: unable to inspect %s.%s",
                    model_name,
                    field_name,
                    exc_info=True,
                )
                continue
            for row in rows:
                value = row.get(field_name)
                if not value:
                    continue
                ref_id = value[0] if isinstance(value, (list, tuple)) else value
                if ref_id in counts:
                    counts[ref_id] += 1
        return counts

    @api.model
    def _is_title_archivable(self):
        """Return True when res.partner.title supports safe archiving."""
        title_model = self.env.get("res.partner.title")
        return bool(title_model and "active" in title_model._fields)

    @api.model
    def _find_stale_title_ids(self, title_ids=None):
        """Return title ids that currently have no linked records."""
        title_model = self.env.get("res.partner.title")
        if title_model is None:
            return []
        domain = [("id", "in", list(title_ids))] if title_ids else []
        titles = title_model.sudo().search(domain).exists()
        if not titles:
            return []
        counts = self._count_references_by_title(titles.ids)
        return [title.id for title in titles if counts.get(title.id, 0) == 0]

    @api.model
    def _cleanup_titles(self, title_ids, action_mode="cleanup"):
        """Safely clean stale titles with server-side recheck.

        Archive when `active` exists, otherwise unlink only when still unused.
        """
        title_model = self.env.get("res.partner.title")
        if title_model is None:
            return {
                "archived": 0,
                "deleted": 0,
                "skipped": 0,
                "errors": 0,
                "lines": [_("Model res.partner.title is not available.")],
            }

        titles = title_model.sudo().browse(list(title_ids)).exists()
        counts = self._count_references_by_title(titles.ids)
        archivable = self._is_title_archivable()
        archived = deleted = skipped = errors = 0
        lines = []

        for title in titles:
            label = "%s (ID %s)" % (title.display_name or title.name or _("Title"), title.id)
            ref_count = counts.get(title.id, 0)
            if ref_count:
                skipped += 1
                lines.append(
                    _("%s: skipped, %s linked record(s) detected during recheck.")
                    % (label, ref_count)
                )
                continue

            try:
                # Recheck just before mutation to reduce race window.
                current_count = self._count_references_by_title([title.id]).get(title.id, 0)
                if current_count:
                    skipped += 1
                    lines.append(
                        _("%s: skipped, %s linked record(s) detected during recheck.")
                        % (label, current_count)
                    )
                    continue

                if archivable:
                    if title.active:
                        title.write({"active": False})
                        archived += 1
                        lines.append(_("%s: archived.") % label)
                    else:
                        skipped += 1
                        lines.append(_("%s: skipped, already archived.") % label)
                else:
                    title.unlink()
                    deleted += 1
                    lines.append(_("%s: deleted.") % label)
            except Exception:
                errors += 1
                _logger.exception(
                    "Stale partner title cleanup: failed to clean title ID %s", title.id
                )
                lines.append(_("%s: error during cleanup (see server logs).") % label)

        self.sudo().create(
            {
                "name": _("Stale Partner Title Cleanup"),
                "user_id": self.env.user.id,
                "action_mode": action_mode,
                "candidate_count": len(titles),
                "archived_count": archived,
                "deleted_count": deleted,
                "skipped_count": skipped,
                "error_count": errors,
                "detail": "\n".join(lines) or _("No titles processed."),
            }
        )
        return {
            "archived": archived,
            "deleted": deleted,
            "skipped": skipped,
            "errors": errors,
            "lines": lines,
        }

    @api.model
    def _cron_cleanup_stale_partner_titles(self):
        """Cron entry point: clean only currently unused titles."""
        stale_ids = self._find_stale_title_ids()
        if not stale_ids:
            self.sudo().create(
                {
                    "name": _("Stale Partner Title Cleanup (Cron)"),
                    "user_id": self.env.user.id,
                    "action_mode": "cron",
                    "candidate_count": 0,
                    "detail": _("No stale partner titles found."),
                }
            )
            return True
        self._cleanup_titles(stale_ids, action_mode="cron")
        return True

    @api.model
    def _build_csv_content(self, rows):
        """Build CSV content from iterable dict rows."""
        output = io.StringIO()
        fieldnames = [
            "title_id",
            "title_name",
            "shortcut",
            "linked_records",
            "selected",
            "status",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})
        return output.getvalue()
