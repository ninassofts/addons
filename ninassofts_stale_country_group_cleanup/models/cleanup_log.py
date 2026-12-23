from odoo import _, api, fields, models


class StaleCountryGroupCleanupLog(models.Model):
    _name = "ninassofts.stale.country.group.cleanup.log"
    _description = "Stale Country Group Cleanup Log"
    _order = "create_date desc, id desc"

    country_group_name = fields.Char(string="Country Group", required=True, readonly=True)
    country_group_id_res = fields.Integer(string="Country Group ID", readonly=True)
    action_taken = fields.Selection(
        [
            ("archive", "Archived"),
            ("unlink", "Deleted"),
            ("none", "None"),
        ],
        string="Action",
        readonly=True,
    )
    linked_record_count = fields.Integer(string="Linked Records", readonly=True)
    linked_models = fields.Text(string="Linked Models", readonly=True)
    status = fields.Selection(
        [
            ("done", "Done"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        required=True,
        readonly=True,
        default="done",
        index=True,
    )
    message = fields.Text(readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Run By",
        readonly=True,
        default=lambda self: self.env.user,
    )

    @api.model
    def _get_country_group_reference_fields(self):
        """Return list of (model_name, field_name, field_type) referencing res.country.group.

        Defensive registry scan: only stored Many2one/M2many fields on
        non-transient, non-abstract models are considered. This module's own
        models are excluded to avoid self-references.
        """
        refs = []
        for model_name in self.env.registry:
            model = self.env.get(model_name)
            if model is None:
                continue
            if model._transient or model._abstract:
                continue
            if model_name.startswith("ninassofts.stale.country.group.cleanup."):
                continue
            for field_name, field in model._fields.items():
                if getattr(field, "comodel_name", None) != "res.country.group":
                    continue
                if field.type not in ("many2one", "many2many"):
                    continue
                if not field.store:
                    continue
                refs.append((model_name, field_name, field.type))
        return refs

    @api.model
    def _count_country_group_references(self, group_id, reference_fields=None):
        """Count records referencing a country group.

        Returns (count, details_text) where details_text lists each matching
        model.field with its record count.
        """
        total = 0
        details = []
        if reference_fields is None:
            reference_fields = self._get_country_group_reference_fields()
        for model_name, field_name, field_type in reference_fields:
            model = self.env.get(model_name)
            if model is None:
                continue
            domain = (
                [(field_name, "=", group_id)]
                if field_type == "many2one"
                else [(field_name, "in", [group_id])]
            )
            try:
                count = model.search_count(domain)
            except Exception:
                # Defensive: skip models/fields that cannot be searched
                # (access restrictions, broken custom fields, etc.).
                continue
            if count:
                total += count
                details.append("%s.%s=%s" % (model_name, field_name, count))
        return total, ", ".join(details)

    @api.model
    def _cleanup_group_if_stale(self, group, reference_fields=None, source="manual"):
        """Archive/delete a country group only when it has no linked records.

        A server-side recheck is always performed before any destructive action.
        Prefer archive when the target model has an ``active`` field; otherwise
        delete only when the group is still unused at deletion time.
        """
        group = group.exists()
        if not group:
            return self.browse()

        if reference_fields is None:
            reference_fields = self._get_country_group_reference_fields()

        linked_count, linked_models = self._count_country_group_references(
            group.id, reference_fields=reference_fields
        )
        vals = {
            "country_group_name": group.name or _("(Unnamed)"),
            "country_group_id_res": group.id,
            "linked_record_count": linked_count,
            "linked_models": linked_models,
            "user_id": self.env.user.id,
            "action_taken": "none",
        }
        if linked_count:
            vals.update(
                {
                    "status": "skipped",
                    "message": _(
                        "Skipped: country group still has linked records (%s)."
                    )
                    % linked_models,
                }
            )
            return self.create(vals)

        has_active = "active" in group._fields
        try:
            # Recheck immediately before action to reduce race window.
            linked_count2, linked_models2 = self._count_country_group_references(
                group.id, reference_fields=reference_fields
            )
            if linked_count2:
                vals.update(
                    {
                        "linked_record_count": linked_count2,
                        "linked_models": linked_models2,
                        "status": "skipped",
                        "message": _(
                            "Skipped: linked records detected during recheck (%s)."
                        )
                        % linked_models2,
                    }
                )
                return self.create(vals)

            if has_active:
                group.write({"active": False})
                vals.update(
                    {
                        "action_taken": "archive",
                        "status": "done",
                        "message": _("Country group archived (no linked records found)."),
                    }
                )
                return self.create(vals)

            # No active field: unlink only after the recheck above confirmed zero links.
            group_name = group.name or _("(Unnamed)")
            group_id = group.id
            group.unlink()
            vals.update(
                {
                    "country_group_name": group_name,
                    "country_group_id_res": group_id,
                    "action_taken": "unlink",
                    "status": "done",
                    "message": _("Country group deleted (no linked records found)."),
                }
            )
            return self.create(vals)
        except Exception as exc:
            vals.update(
                {
                    "status": "error",
                    "message": _("Cleanup failed: %s") % str(exc),
                }
            )
            return self.create(vals)

    @api.model
    def cron_cleanup_stale_country_groups(self):
        """Safely clean stale country groups with no linked records.

        Disabled by default. The cron only processes groups that are currently
        unused according to the defensive registry scan and server-side recheck.
        """
        groups = self.env["res.country.group"].search([])
        reference_fields = self._get_country_group_reference_fields()
        for group in groups:
            self._cleanup_group_if_stale(
                group,
                reference_fields=reference_fields,
                source="cron",
            )
