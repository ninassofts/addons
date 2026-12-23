from odoo import _, api, fields, models


class StaleJournalGroupCleanupLog(models.Model):
    _name = "ninassofts.stale.journal.group.cleanup.log"
    _description = "Stale Journal Group Cleanup Log"
    _order = "create_date desc, id desc"
    _rec_name = "display_label"

    display_label = fields.Char(
        string="Label",
        compute="_compute_display_label",
        store=True,
    )
    group_id_snapshot = fields.Integer(string="Journal Group ID", index=True)
    group_name = fields.Char(string="Journal Group Name")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        index=True,
    )
    action_taken = fields.Selection(
        [
            ("dry_run", "Dry Run"),
            ("archived", "Archived"),
            ("unlinked", "Deleted"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Action",
        required=True,
        default="dry_run",
        index=True,
    )
    references_count = fields.Integer(string="References Count")
    references_detail = fields.Text(string="References Detail")
    message = fields.Text(string="Message")
    user_id = fields.Many2one(
        "res.users",
        string="Run By",
        default=lambda self: self.env.user,
        required=True,
        index=True,
    )

    @api.depends("group_name", "group_id_snapshot", "action_taken")
    def _compute_display_label(self):
        action_labels = dict(self._fields["action_taken"].selection)
        for record in self:
            name = record.group_name or _("Unknown")
            action = action_labels.get(record.action_taken, record.action_taken or "")
            record.display_label = "[%s] %s (#%s)" % (
                action,
                name,
                record.group_id_snapshot or 0,
            )

    @api.model
    def _get_group_reference_fields(self):
        """Return sorted [(model_name, field_name)] for stored Many2one fields
        pointing to account.journal.group.

        Defensive scan: we inspect the registry so the module stays compatible
        when the linking field name differs across Odoo versions/customizations.
        """
        group_model = "account.journal.group"
        result = set()
        for model_name in self.env.registry:
            if not model_name or model_name.startswith("_"):
                continue
            model = self.env.get(model_name)
            if model is None:
                continue
            if model._abstract or model._transient or not model._auto:
                continue
            for field_name, field in model._fields.items():
                if getattr(field, "type", None) != "many2one":
                    continue
                if getattr(field, "comodel_name", None) != group_model:
                    continue
                if not getattr(field, "store", False):
                    continue
                result.add((model_name, field_name))
        return sorted(result)

    @api.model
    def _collect_group_reference_counts(self, group_ids):
        """Count linked records per journal group.

        Returns:
            dict: {group_id: {"count": int, "details": str, "items": [(model, field, count)]}}

        Uses search_count per (model, field, group) for maximum compatibility
        across Odoo versions (read_group/_read_group signature differs).
        Journal group cardinality is expected to be small.
        """
        counts = {
            group_id: {"count": 0, "details": "", "items": []}
            for group_id in group_ids
        }
        if not group_ids:
            return counts

        for model_name, field_name in self._get_group_reference_fields():
            model = self.env.get(model_name)
            if model is None or field_name not in model._fields:
                continue
            for group_id in group_ids:
                try:
                    # sudo() is used only to read reference counts reliably for the
                    # admin-only cleanup decision; no data is exposed to non-admins.
                    count = model.sudo().search_count([(field_name, "=", group_id)])
                except Exception:
                    # Defensive: skip incompatible custom models/fields.
                    continue
                if count:
                    counts[group_id]["count"] += count
                    counts[group_id]["items"].append((model_name, field_name, count))

        for group_id, data in counts.items():
            details = ", ".join(
                "%s.%s=%s" % (model_name, field_name, count)
                for model_name, field_name, count in data["items"]
            )
            data["details"] = details or _("No linked records found.")
        return counts

    @api.model
    def _is_group_stale(self, ref_data=None):
        ref_data = ref_data or {}
        return ref_data.get("count", 0) == 0

    @api.model
    def _get_group_company(self, group):
        company = group.company_id if "company_id" in group._fields else False
        return company

    @api.model
    def _cleanup_groups(self, group_ids, dry_run=False):
        """Preview or clean journal groups safely.

        Safety rules:
        - server-side recheck of references before cleanup
        - archive when 'active' field exists
        - unlink only when active is unavailable and references are still zero
        """
        if not group_ids:
            return {"processed": 0, "archived": 0, "unlinked": 0, "skipped": 0, "errors": 0}

        group_model = self.env["account.journal.group"].sudo()
        groups = group_model.with_context(active_test=False).browse(group_ids).exists()
        ref_counts = self._collect_group_reference_counts(groups.ids)

        summary = {"processed": 0, "archived": 0, "unlinked": 0, "skipped": 0, "errors": 0}
        for group in groups:
            summary["processed"] += 1
            ref_data = ref_counts.get(group.id, {"count": 0, "details": _("No linked records found.")})
            company = self._get_group_company(group)
            vals_common = {
                "group_id_snapshot": group.id,
                "group_name": group.display_name or group.name or str(group.id),
                "company_id": company.id if company else False,
                "references_count": ref_data.get("count", 0),
                "references_detail": ref_data.get("details", ""),
                "user_id": self.env.user.id,
            }

            if ref_data.get("count", 0) > 0:
                self.sudo().create(
                    {
                        **vals_common,
                        "action_taken": "skipped",
                        "message": _("Skipped: linked journals/records still exist."),
                    }
                )
                summary["skipped"] += 1
                continue

            if dry_run:
                self.sudo().create(
                    {
                        **vals_common,
                        "action_taken": "dry_run",
                        "message": _("Dry run: group is stale and eligible for cleanup."),
                    }
                )
                continue

            # Server-side recheck immediately before mutation.
            fresh_counts = self._collect_group_reference_counts([group.id])
            fresh = fresh_counts.get(group.id, {"count": 0, "details": _("No linked records found.")})
            if fresh.get("count", 0) > 0:
                self.sudo().create(
                    {
                        **vals_common,
                        "references_count": fresh.get("count", 0),
                        "references_detail": fresh.get("details", ""),
                        "action_taken": "skipped",
                        "message": _("Skipped during recheck: linked records were detected."),
                    }
                )
                summary["skipped"] += 1
                continue

            try:
                if "active" in group._fields:
                    group.write({"active": False})
                    action_taken = "archived"
                    message = _("Archived stale journal group.")
                    summary["archived"] += 1
                else:
                    # No active field: only delete when still unused (rechecked above).
                    group.unlink()
                    action_taken = "unlinked"
                    message = _("Deleted stale journal group (no active field available).")
                    summary["unlinked"] += 1
                self.sudo().create(
                    {
                        **vals_common,
                        "references_count": fresh.get("count", 0),
                        "references_detail": fresh.get("details", ""),
                        "action_taken": action_taken,
                        "message": message,
                    }
                )
            except Exception as exc:
                self.sudo().create(
                    {
                        **vals_common,
                        "references_count": fresh.get("count", 0),
                        "references_detail": fresh.get("details", ""),
                        "action_taken": "error",
                        "message": _("Cleanup failed: %s") % str(exc),
                    }
                )
                summary["errors"] += 1
        return summary

    @api.model
    def cron_cleanup_stale_journal_groups(self):
        """Cron entry point (disabled by default).

        Scans all journal groups and safely cleans stale ones.
        """
        group_model = self.env["account.journal.group"].sudo().with_context(active_test=False)
        groups = group_model.search([])
        if not groups:
            return True
        ref_counts = self._collect_group_reference_counts(groups.ids)
        stale_ids = [group.id for group in groups if ref_counts.get(group.id, {}).get("count", 0) == 0]
        if stale_ids:
            self._cleanup_groups(stale_ids, dry_run=False)
        return True
