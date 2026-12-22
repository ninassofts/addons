from odoo import _, api, fields, models


class StaleUtmMediumCleanupLog(models.Model):
    _name = "ninassofts.stale.utm.medium.cleanup.log"
    _description = "Stale UTM Medium Cleanup Log"
    _order = "create_date desc, id desc"

    medium_name = fields.Char(string="Medium Name", required=True, readonly=True)
    medium_id = fields.Many2one(
        "utm.medium",
        string="Medium",
        ondelete="set null",
        readonly=True,
        index=True,
    )
    action_taken = fields.Selection(
        [
            ("archive", "Archived"),
            ("unlink", "Deleted"),
            ("skip", "Skipped"),
        ],
        string="Action",
        required=True,
        readonly=True,
    )
    result = fields.Selection(
        [
            ("done", "Done"),
            ("skipped", "Skipped"),
            ("error", "Error"),
        ],
        string="Result",
        required=True,
        readonly=True,
    )
    reference_count = fields.Integer(string="References Found", readonly=True)
    details = fields.Text(string="Details", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Performed By",
        default=lambda self: self.env.user,
        readonly=True,
        index=True,
    )

    @api.model
    def _get_medium_reference_fields(self):
        """Return (model_name, field_name) pairs for Many2one fields targeting utm.medium.

        Defensive registry scan:
        - excludes abstract/transient/non-auto models
        - excludes this module's own models to avoid self-reference blocking
        """
        result = []
        for model_name, model in self.env.registry.items():
            if not model_name or model_name.startswith("_"):
                continue
            if model._abstract or model._transient or not model._auto:
                continue
            for field_name, field in model._fields.items():
                if field.type != "many2one":
                    continue
                if getattr(field, "comodel_name", None) != "utm.medium":
                    continue
                # Exclude own module models (log references cleaned medium).
                if model_name.startswith("ninassofts.stale.utm.medium.cleanup."):
                    continue
                result.append((model_name, field_name))
        return sorted(set(result))

    @api.model
    def _count_medium_references(self, medium):
        """Count records referencing a utm.medium across registry.

        Returns (count, details_text).
        """
        medium.ensure_one()
        total = 0
        details = []
        for model_name, field_name in self._get_medium_reference_fields():
            model = self.env.get(model_name)
            if model is None or field_name not in model._fields:
                continue
            try:
                count = model.search_count([(field_name, "=", medium.id)])
            except Exception:
                # Defensive: skip models that cannot be queried safely (access/SQL view/etc.).
                continue
            if count:
                total += count
                details.append("%s.%s=%s" % (model_name, field_name, count))
        return total, ", ".join(details) if details else _("No linked records found.")

    @api.model
    def _cleanup_one_medium(self, medium, dry_run=False):
        """Safely archive or delete one medium after server-side recheck.

        Returns a dict with action_taken/result/reference_count/details/medium_name.
        """
        medium.ensure_one()
        medium_name = medium.display_name
        ref_count, ref_details = self._count_medium_references(medium)
        if ref_count > 0:
            return {
                "medium_name": medium_name,
                "action_taken": "skip",
                "result": "skipped",
                "reference_count": ref_count,
                "details": _("Skipped: linked records still exist (%s).") % ref_details,
            }

        if dry_run:
            return {
                "medium_name": medium_name,
                "action_taken": "skip",
                "result": "skipped",
                "reference_count": 0,
                "details": _("Dry-run: medium is unused and eligible for cleanup."),
            }

        # Prefer archive when active field exists.
        if "active" in medium._fields:
            # Recheck just before write (defensive).
            ref_count2, ref_details2 = self._count_medium_references(medium)
            if ref_count2 > 0:
                return {
                    "medium_name": medium_name,
                    "action_taken": "skip",
                    "result": "skipped",
                    "reference_count": ref_count2,
                    "details": _("Skipped before archive: linked records detected (%s).") % ref_details2,
                }
            medium.write({"active": False})
            return {
                "medium_name": medium_name,
                "action_taken": "archive",
                "result": "done",
                "reference_count": 0,
                "details": _("Archived unused medium (active set to False)."),
            }

        # No active field: only unlink when still unused (server-side recheck).
        ref_count2, ref_details2 = self._count_medium_references(medium)
        if ref_count2 > 0:
            return {
                "medium_name": medium_name,
                "action_taken": "skip",
                "result": "skipped",
                "reference_count": ref_count2,
                "details": _("Skipped before deletion: linked records detected (%s).") % ref_details2,
            }
        # Keep name for log before unlink.
        medium.unlink()
        return {
            "medium_name": medium_name,
            "action_taken": "unlink",
            "result": "done",
            "reference_count": 0,
            "details": _("Deleted unused medium '%s' (no active field on utm.medium).") % medium_name,
        }

    @api.model
    def _log_action(self, medium, payload):
        vals = {
            "medium_name": payload.get("medium_name")
            or (medium.display_name if medium and medium.exists() else _("Unknown")),
            "medium_id": medium.id if medium and medium.exists() else False,
            "action_taken": payload.get("action_taken", "skip"),
            "result": payload.get("result", "skipped"),
            "reference_count": payload.get("reference_count", 0),
            "details": payload.get("details", ""),
            "user_id": self.env.user.id,
        }
        return self.create(vals)

    @api.model
    def cron_cleanup_unused_mediums(self):
        """Cron (OFF by default): scan and safely clean unused utm.medium records."""
        mediums = self.env["utm.medium"].search([])
        cleaned = 0
        for medium in mediums:
            try:
                payload = self._cleanup_one_medium(medium)
            except Exception as exc:
                self._log_action(
                    medium,
                    {
                        "medium_name": medium.display_name if medium.exists() else _("Unknown"),
                        "action_taken": "skip",
                        "result": "error",
                        "reference_count": 0,
                        "details": _("Error during cleanup: %s") % str(exc),
                    },
                )
                continue
            # Log only actual cleanup actions and errors to avoid noisy logs.
            if payload.get("result") == "done":
                self._log_action(medium, payload)
                cleaned += 1
        return cleaned
