import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StaleProductTagCleanupWizard(models.TransientModel):
    _name = "ninassofts.stale.product.tag.cleanup.wizard"
    _description = "Stale Product Tag Cleanup Wizard"

    name_filter = fields.Char(
        string="Name Contains",
        help="Optional case-insensitive filter on the tag name.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.stale.product.tag.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Preview Lines",
    )
    total_found = fields.Integer(string="Tags Found", readonly=True)
    preview_done = fields.Boolean(default=False)
    note = fields.Char(readonly=True)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _get_tag_product_relation_fields(self):
        """Return product.tag relation field names linking to product records.

        Defensive: the exact field name can vary across Odoo versions/customizations.
        We only consider m2m/o2m relations to product.template or product.product.
        """
        Tag = self.env["product.tag"]
        candidates = ("product_template_ids", "product_product_ids", "product_ids")
        fields_found = []
        for fname in candidates:
            field = Tag._fields.get(fname)
            if field and field.type in ("many2many", "one2many") and getattr(field, "comodel_name", None) in (
                "product.template",
                "product.product",
            ):
                fields_found.append(fname)
        if not fields_found:
            for fname, field in Tag._fields.items():
                if field.type in ("many2many", "one2many") and getattr(field, "comodel_name", None) in (
                    "product.template",
                    "product.product",
                ):
                    fields_found.append(fname)
        # Keep stable order and uniqueness.
        seen = set()
        result = []
        for fname in fields_found:
            if fname not in seen:
                seen.add(fname)
                result.append(fname)
        return result

    @api.model
    def _is_tag_unused(self, tag):
        """Server-side check: a tag is unused when no linked product records exist."""
        relation_fields = self._get_tag_product_relation_fields()
        if not relation_fields:
            # Fail safe: if we cannot determine links, do not treat as unused.
            return False, 0
        total = 0
        for fname in relation_fields:
            # Use count/len on the relation; sudo not needed, admin-only wizard.
            value = tag[fname]
            count = len(value)
            total += count
            if count:
                return False, total
        return True, 0

    @api.model
    def _get_unused_tags(self, name_filter=None):
        Tag = self.env["product.tag"]
        domain = []
        if name_filter:
            domain.append(("name", "ilike", name_filter.strip()))

        # When 'active' exists, target active tags by default: archived tags are
        # already out of the active catalog. If 'active' does not exist, search normally.
        tags = Tag.search(domain, order="name, id")

        relation_fields = self._get_tag_product_relation_fields()
        if not relation_fields:
            raise UserError(
                _(
                    "Cannot determine product links on product.tag (no known product relation field found). "
                    "Cleanup aborted to avoid unsafe deletion."
                )
            )

        unused = Tag.browse()
        counts = {}
        for tag in tags:
            is_unused, _total = self._is_tag_unused(tag)
            if is_unused:
                unused |= tag
                counts[tag.id] = 0
        return unused, counts, relation_fields

    def _create_log(self, mode, found=0, cleaned=0, skipped=0, detail=""):
        self.ensure_one()
        return self.env["ninassofts.stale.product.tag.cleanup.log"].create(
            {
                "name": _("Stale Product Tag Cleanup - %s") % fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": mode,
                "name_filter": self.name_filter or False,
                "total_found": found,
                "total_cleaned": cleaned,
                "total_skipped": skipped,
                "detail": detail or False,
            }
        )

    def _reload_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _populate_preview(self):
        self.ensure_one()
        unused_tags, _counts, relation_fields = self._get_unused_tags(self.name_filter)

        # Reset lines.
        self.line_ids.unlink()
        lines_vals = []
        for tag in unused_tags:
            lines_vals.append(
                {
                    "wizard_id": self.id,
                    "tag_id": tag.id,
                    "tag_name": tag.display_name,
                    "product_count": 0,
                    "selected": True,
                }
            )
        if lines_vals:
            self.env["ninassofts.stale.product.tag.cleanup.wizard.line"].create(lines_vals)

        self.write(
            {
                "total_found": len(unused_tags),
                "preview_done": True,
                "note": _("%s unused tag(s) found.") % len(unused_tags),
            }
        )
        return unused_tags, relation_fields

    def action_preview(self):
        self.ensure_one()
        unused_tags, relation_fields = self._populate_preview()

        detail_lines = [
            _("Dry-run preview"),
            _("Name filter: %s") % (self.name_filter or _("(none)")),
            _("Relation fields checked: %s") % ", ".join(relation_fields),
            _("Unused tags found: %s") % len(unused_tags),
        ]
        for tag in unused_tags:
            detail_lines.append("- [%s] %s" % (tag.id, tag.display_name))
        self._create_log(mode="dry_run", found=len(unused_tags), detail="\n".join(detail_lines))
        return self._reload_action()

    def action_cleanup(self):
        self.ensure_one()
        if not self.preview_done:
            raise UserError(_("Please run Preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected and l.tag_id)
        if not selected_lines:
            raise UserError(_("No selected tag to clean."))

        Tag = self.env["product.tag"]
        has_active = "active" in Tag._fields
        cleaned = []
        skipped = []
        relation_fields = self._get_tag_product_relation_fields()
        if not relation_fields:
            raise UserError(
                _(
                    "Cannot determine product links on product.tag (no known product relation field found). "
                    "Cleanup aborted to avoid unsafe deletion."
                )
            )

        for line in selected_lines:
            tag = line.tag_id.exists()
            if not tag:
                skipped.append(_("(missing tag) id=%s") % line.tag_id.id)
                continue

            # Server-side recheck at action time.
            is_unused, linked_count = self._is_tag_unused(tag)
            if not is_unused:
                skipped.append(_("%s (skipped: %s linked product(s))") % (tag.display_name, linked_count))
                continue

            if has_active:
                # Archive unused tag; safe and reversible.
                if tag.active:
                    tag.write({"active": False})
                    cleaned.append(_("%s (archived)") % tag.display_name)
                else:
                    # Already archived and still unused; count as cleaned/no-op.
                    cleaned.append(_("%s (already archived)") % tag.display_name)
            else:
                # No active field: only delete when still unused (rechecked above).
                tag_name = tag.display_name
                tag.unlink()
                cleaned.append(_("%s (deleted)") % tag_name)

        detail_lines = [
            _("Cleanup executed"),
            _("Name filter: %s") % (self.name_filter or _("(none)")),
            _("Relation fields checked: %s") % ", ".join(relation_fields),
            _("Selected: %s") % len(selected_lines),
            _("Cleaned: %s") % len(cleaned),
            _("Skipped: %s") % len(skipped),
            "",
            _("Cleaned tags:"),
        ]
        detail_lines.extend(["- %s" % item for item in cleaned] or ["- %s" % _("(none)")])
        detail_lines.append("")
        detail_lines.append(_("Skipped tags:"))
        detail_lines.extend(["- %s" % item for item in skipped] or ["- %s" % _("(none)")])

        self._create_log(
            mode="cleanup",
            found=len(self.line_ids),
            cleaned=len(cleaned),
            skipped=len(skipped),
            detail="\n".join(detail_lines),
        )

        # Refresh preview to reflect current state.
        # Rebuild lines from current selection context (same filter) for clarity.
        self.action_preview()
        # action_preview creates a dry_run log and reloads; adjust note to include result.
        self.note = _(
            "Cleanup done: %s cleaned, %s skipped. Preview refreshed."
        ) % (len(cleaned), len(skipped))
        return self._reload_action()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No lines to export. Run Preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["tag_id", "tag_name", "product_count", "selected"])
        for line in self.line_ids:
            writer.writerow(
                [
                    line.tag_id.id if line.tag_id else "",
                    line.tag_name or "",
                    line.product_count,
                    "yes" if line.selected else "no",
                ]
            )

        content = base64.b64encode(output.getvalue().encode("utf-8"))
        filename = "stale_product_tags_preview.csv"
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

    @api.model
    def _cron_cleanup_stale_product_tags(self):
        """Optional cron (disabled by default): clean unused product tags.

        Safe by design:
        - only tags with no linked products
        - server-side recheck per tag
        - archive if active field exists, else unlink
        - logs summary
        """
        unused_tags, _counts, relation_fields = self._get_unused_tags(name_filter=None)
        Tag = self.env["product.tag"]
        has_active = "active" in Tag._fields
        cleaned = 0
        skipped = 0
        details = [
            _("Cron cleanup"),
            _("Relation fields checked: %s") % ", ".join(relation_fields),
            _("Unused tags found: %s") % len(unused_tags),
        ]
        for tag in unused_tags:
            tag = tag.exists()
            if not tag:
                skipped += 1
                continue
            is_unused, linked_count = self._is_tag_unused(tag)
            if not is_unused:
                skipped += 1
                details.append(_("- %s skipped (%s linked product(s))") % (tag.display_name, linked_count))
                continue
            if has_active:
                if tag.active:
                    tag.write({"active": False})
                cleaned += 1
                details.append(_("- %s archived") % tag.display_name)
            else:
                name = tag.display_name
                tag.unlink()
                cleaned += 1
                details.append(_("- %s deleted") % name)

        self.env["ninassofts.stale.product.tag.cleanup.log"].create(
            {
                "name": _("Stale Product Tag Cleanup - Cron - %s") % fields.Datetime.now(),
                "executed_by_id": self.env.user.id,
                "executed_at": fields.Datetime.now(),
                "mode": "cron",
                "name_filter": False,
                "total_found": len(unused_tags),
                "total_cleaned": cleaned,
                "total_skipped": skipped,
                "detail": "\n".join(details),
            }
        )


class StaleProductTagCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.stale.product.tag.cleanup.wizard.line"
    _description = "Stale Product Tag Cleanup Wizard Line"
    _order = "tag_name, id"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.stale.product.tag.cleanup.wizard",
        required=True,
        ondelete="cascade",
    )
    tag_id = fields.Many2one(
        comodel_name="product.tag",
        string="Product Tag",
        required=False,
        ondelete="set null",
        readonly=True,
    )
    tag_name = fields.Char(string="Tag Name", readonly=True)
    product_count = fields.Integer(string="Linked Products", readonly=True)
    selected = fields.Boolean(default=True)
