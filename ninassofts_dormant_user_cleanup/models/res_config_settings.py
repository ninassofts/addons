from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

PARAM_THRESHOLD = "ninassofts_dormant_user_cleanup.threshold_days"
PARAM_EXCLUDE_GROUP_IDS = "ninassofts_dormant_user_cleanup.exclude_group_ids"
PARAM_CRON_ENABLED = "ninassofts_dormant_user_cleanup.cron_enabled"
DEFAULT_THRESHOLD_DAYS = 90


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # TODO (20.0): verify res.config.settings field/config_parameter patterns remain unchanged.

    ninassofts_dormant_threshold_days = fields.Integer(
        string="Dormant Threshold (Days)",
        config_parameter=PARAM_THRESHOLD,
        default=DEFAULT_THRESHOLD_DAYS,
        help="Internal users with no login or last login older than this number of days are considered dormant.",
    )
    ninassofts_dormant_exclude_group_ids = fields.Many2many(
        comodel_name="res.groups",
        string="Excluded Groups",
        help="Users belonging to these groups are never proposed or archived by Dormant User Cleanup.",
    )
    ninassofts_dormant_cron_enabled = fields.Boolean(
        string="Enable Automatic Cleanup (Cron)",
        help="When enabled, the scheduled action archives dormant internal users using the configured rules. "
             "Disabled by default. Review exclusions and threshold before enabling.",
    )

    @api.constrains("ninassofts_dormant_threshold_days")
    def _check_ninassofts_dormant_threshold_days(self):
        for rec in self:
            if rec.ninassofts_dormant_threshold_days < 1:
                raise ValidationError(_("The dormant threshold must be at least 1 day."))

    @api.model
    def _ninassofts_default_exclude_group_ids(self):
        group = self.env.ref("base.group_system", raise_if_not_found=False)
        return group.ids if group else []

    @api.model
    def get_values(self):
        res = super().get_values()
        # sudo() is used only to read system config parameters (admin-only settings context).
        icp = self.env["ir.config_parameter"].sudo()
        threshold = icp.get_param(PARAM_THRESHOLD, default=str(DEFAULT_THRESHOLD_DAYS))
        try:
            threshold = int(threshold)
        except (TypeError, ValueError):
            threshold = DEFAULT_THRESHOLD_DAYS
        if threshold < 1:
            threshold = DEFAULT_THRESHOLD_DAYS

        raw_group_ids = icp.get_param(PARAM_EXCLUDE_GROUP_IDS, default="")
        group_ids = []
        if raw_group_ids:
            for part in raw_group_ids.split(","):
                part = part.strip()
                if part.isdigit():
                    group_ids.append(int(part))
        if not group_ids:
            group_ids = self._ninassofts_default_exclude_group_ids()

        # Keep only existing groups
        existing_groups = self.env["res.groups"].browse(group_ids).exists()

        cron_enabled = icp.get_param(PARAM_CRON_ENABLED, default="False") == "True"
        res.update(
            ninassofts_dormant_threshold_days=threshold,
            ninassofts_dormant_exclude_group_ids=[(6, 0, existing_groups.ids)],
            ninassofts_dormant_cron_enabled=cron_enabled,
        )
        return res

    def set_values(self):
        super().set_values()
        # sudo() is used only to persist system config parameters (admin-only settings context).
        icp = self.env["ir.config_parameter"].sudo()
        for rec in self:
            group_ids = rec.ninassofts_dormant_exclude_group_ids.ids
            # Always enforce system admin group exclusion as a safety floor.
            admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
            if admin_group and admin_group.id not in group_ids:
                group_ids.append(admin_group.id)
            icp.set_param(PARAM_THRESHOLD, str(rec.ninassofts_dormant_threshold_days or DEFAULT_THRESHOLD_DAYS))
            icp.set_param(PARAM_EXCLUDE_GROUP_IDS, ",".join(str(gid) for gid in sorted(set(group_ids))))
            icp.set_param(PARAM_CRON_ENABLED, "True" if rec.ninassofts_dormant_cron_enabled else "False")
            rec._ninassofts_sync_cron(rec.ninassofts_dormant_cron_enabled)

    def _ninassofts_sync_cron(self, enabled):
        """Enable/disable the module cron. Admin-only setting; no sudo required beyond normal admin rights."""
        cron = self.env.ref(
            "ninassofts_dormant_user_cleanup.ir_cron_ninassofts_dormant_user_cleanup",
            raise_if_not_found=False,
        )
        if cron and cron.active != bool(enabled):
            cron.write({"active": bool(enabled)})
