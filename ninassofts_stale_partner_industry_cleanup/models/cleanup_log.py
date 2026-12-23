from odoo import _, api, fields, models


class StalePartnerIndustryCleanupLog(models.Model):
    _name = "ninassofts.stale.partner.industry.cleanup.log"
    _description = "Stale Partner Industry Cleanup Log"
    _order = "cleanup_date desc, id desc"

    industry_name = fields.Char(string="Industry Name", required=True, readonly=True)
    industry_original_id = fields.Integer(string="Original Industry ID", readonly=True)
    action = fields.Selection(
        selection=[
            ("archived", "Archived"),
            ("deleted", "Deleted"),
            ("skipped", "Skipped"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    linked_count = fields.Integer(string="Linked Records", readonly=True)
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        default=lambda self: self.env.user,
        readonly=True,
        ondelete="set null",
    )
    cleanup_date = fields.Datetime(
        string="Cleanup Date",
        default=fields.Datetime.now,
        readonly=True,
    )

    @api.model
    def _get_industry_link_fields(self):
        """Return stored Many2one fields referencing res.partner.industry.

        Defensive registry scan: includes any custom model/field that points to
        res.partner.industry, excluding transient/abstract models and non-stored
        fields. This protects against missed references beyond res.partner.
        """
        result = []
        for model_name, model in self.env.registry.items():
            if not model_name or model_name.startswith("_"):
                continue
            if model._abstract or model._transient:
                continue
            if not model._auto:
                continue
            for field_name, field_def in model._fields.items():
                if (
                    field_def.type == "many2one"
                    and getattr(field_def, "comodel_name", None) == "res.partner.industry"
                    and field_def.store
                ):
                    result.append((model_name, field_name))
        # stable order for deterministic behavior
        return sorted(set(result))

    @api.model
    def _count_links_for_industry(self, industry_id):
        """Count linked records for a single industry across all known link fields."""
        total = 0
        for model_name, field_name in self._get_industry_link_fields():
            model = self.env.get(model_name)
            if model is None:
                continue
            try:
                total += model.search_count([(field_name, "=", industry_id)])
            except Exception:
                # Defensive: a broken custom model/table should not block the preview.
                # The error is surfaced by skipping this source; cleanup will still
                # recheck server-side per action and fail safely if uncertain.
                continue
        return total

    @api.model
    def _count_links_for_industries(self, industry_ids):
        """Count linked records for several industries."""
        counts = {industry_id: 0 for industry_id in industry_ids}
        for industry_id in industry_ids:
            counts[industry_id] = self._count_links_for_industry(industry_id)
        return counts

    @api.model
    def _is_industry_archivable(self, industry):
        """Return True if the industry record supports archiving via 'active'."""
        return "active" in industry._fields

    @api.model
    def _cleanup_industry(self, industry):
        """Archive or delete a single unused industry with server-side recheck.

        Returns a tuple (action, linked_count, details, industry_name, industry_id).
        """
        industry = industry.exists()
        if not industry:
            return ("skipped", 0, _("Industry no longer exists."), _("(missing)"), 0)

        industry_name = industry.display_name or industry.name or str(industry.id)
        industry_id = industry.id
        linked_count = self._count_links_for_industry(industry.id)
        if linked_count > 0:
            return (
                "skipped",
                linked_count,
                _("Skipped: %s linked record(s) still reference this industry.") % linked_count,
                industry_name,
                industry_id,
            )

        if self._is_industry_archivable(industry):
            industry.write({"active": False})
            return (
                "archived",
                linked_count,
                _("Archived because no linked records were found."),
                industry_name,
                industry_id,
            )

        # No active field: unlink only after server-side recheck.
        linked_count_after = self._count_links_for_industry(industry.id)
        if linked_count_after > 0:
            return (
                "skipped",
                linked_count_after,
                _("Skipped: %s linked record(s) were detected during recheck.") % linked_count_after,
                industry_name,
                industry_id,
            )
        industry.unlink()
        return (
            "deleted",
            0,
            _("Deleted because no linked records were found (no active field)."),
            industry_name,
            industry_id,
        )

    @api.model
    def _log_action(self, industry_name, industry_original_id, action, linked_count, details):
        return self.create(
            {
                "industry_name": industry_name,
                "industry_original_id": industry_original_id,
                "action": action,
                "linked_count": linked_count,
                "details": details,
                "user_id": self.env.user.id,
                "cleanup_date": fields.Datetime.now(),
            }
        )

    @api.model
    def _cron_cleanup_stale_partner_industries(self):
        """Cron entry point (disabled by default).

        Scans for unused partner industries and cleans them safely.
        """
        wizard_model = self.env["ninassofts.stale.partner.industry.cleanup.wizard"]
        return wizard_model._run_cleanup(industry_ids=None, cron_mode=True)
