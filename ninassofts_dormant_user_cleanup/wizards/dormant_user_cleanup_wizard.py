import base64
import csv
import io

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

PARAM_THRESHOLD = "ninassofts_dormant_user_cleanup.threshold_days"
PARAM_EXCLUDE_GROUP_IDS = "ninassofts_dormant_user_cleanup.exclude_group_ids"
PARAM_CRON_ENABLED = "ninassofts_dormant_user_cleanup.cron_enabled"
DEFAULT_THRESHOLD_DAYS = 90

# TODO (20.0): validate on a real Odoo 20.0 instance:
# - res.users.login_date field name/type/presence (strategy is defensive but must be confirmed)
# - res.users.log model/schema (create_uid/create_date) for fallback
# - res.config_parameter access patterns
# - web content download URL pattern used by CSV export


class NinassoftsDormantUserCleanupWizard(models.TransientModel):
    _name = "ninassofts.dormant.user.cleanup.wizard"
    _description = "Dormant User Cleanup Wizard"

    threshold_days = fields.Integer(
        string="Inactivity Threshold (Days)",
        default=lambda self: self._default_threshold_days(),
        required=True,
        help="Users whose last login is older than this number of days are considered dormant.",
    )
    include_never_logged_in = fields.Boolean(
        string="Include Never Logged In",
        default=True,
    )
    include_inactive_since = fields.Boolean(
        string="Include Inactive Since Threshold",
        default=True,
    )
    exclude_group_ids = fields.Many2many(
        comodel_name="res.groups",
        relation="ninassofts_dormant_cleanup_wizard_group_rel",
        column1="wizard_id",
        column2="group_id",
        string="Excluded Groups",
        default=lambda self: self._default_exclude_group_ids(),
        help="Users in these groups will never be proposed or archived.",
    )
    exclude_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="ninassofts_dormant_cleanup_wizard_user_rel",
        column1="wizard_id",
        column2="user_id",
        string="Excluded Users",
        help="Specific users to exclude from the report and archive action.",
    )
    only_internal = fields.Boolean(
        string="Internal Users Only",
        default=True,
        readonly=True,
        help="V1 safety guard: only internal users (share=False) are considered.",
    )
    dry_run = fields.Boolean(
        string="Dry Run",
        default=True,
        readonly=True,
        help="Preview mode. No user is archived until you click the archive action.",
    )
    line_ids = fields.One2many(
        comodel_name="ninassofts.dormant.user.cleanup.wizard.line",
        inverse_name="wizard_id",
        string="Candidates",
    )
    candidate_count = fields.Integer(
        string="Candidate Count",
        compute="_compute_counts",
    )
    selected_count = fields.Integer(
        string="Selected Count",
        compute="_compute_counts",
    )
    protected_count = fields.Integer(
        string="Protected Count",
        compute="_compute_counts",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("preview", "Preview"),
            ("done", "Done"),
        ],
        default="draft",
        required=True,
    )
    last_signal_source = fields.Char(
        string="Last Login Signal",
        readonly=True,
    )
    csv_file = fields.Binary(string="CSV File", readonly=True)
    csv_filename = fields.Char(string="CSV Filename", readonly=True)
    result_message = fields.Text(string="Result", readonly=True)

    @api.model
    def _default_threshold_days(self):
        # sudo() is used only to read system config parameters (admin-only settings context).
        icp = self.env["ir.config_parameter"].sudo()
        value = icp.get_param(PARAM_THRESHOLD, default=str(DEFAULT_THRESHOLD_DAYS))
        try:
            value_int = int(value)
        except (TypeError, ValueError):
            value_int = DEFAULT_THRESHOLD_DAYS
        return value_int if value_int >= 1 else DEFAULT_THRESHOLD_DAYS

    @api.model
    def _default_exclude_group_ids(self):
        # sudo() is used only to read system config parameters (admin-only settings context).
        icp = self.env["ir.config_parameter"].sudo()
        raw = icp.get_param(PARAM_EXCLUDE_GROUP_IDS, default="")
        ids = []
        if raw:
            for part in raw.split(","):
                part = part.strip()
                if part.isdigit():
                    ids.append(int(part))
        if not ids:
            admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
            ids = admin_group.ids if admin_group else []
        return [(6, 0, self.env["res.groups"].browse(ids).exists().ids)]

    @api.constrains("threshold_days")
    def _check_threshold_days(self):
        for rec in self:
            if rec.threshold_days < 1:
                raise ValidationError(_("The inactivity threshold must be at least 1 day."))

    @api.depends("line_ids", "line_ids.selected", "line_ids.is_protected")
    def _compute_counts(self):
        for rec in self:
            rec.candidate_count = len(rec.line_ids)
            rec.selected_count = len(rec.line_ids.filtered(lambda l: l.selected and not l.is_protected))
            rec.protected_count = len(rec.line_ids.filtered("is_protected"))

    # -------------------------
    # Safety / detection helpers
    # -------------------------

    @api.model
    def _get_protected_user_ids(self, exclude_group_ids=None, exclude_user_ids=None):
        """Return user IDs that must never be archived.

        Server-side guardrail: this is re-checked at archive time.
        """
        protected = set()

        # Superuser (technical root user)
        root = self.env.ref("base.user_root", raise_if_not_found=False)
        if root:
            protected.add(root.id)
        protected.add(1)  # safety net for superuser id

        # Public user
        public_user = self.env.ref("base.public_user", raise_if_not_found=False)
        if public_user:
            protected.add(public_user.id)

        # Default template user
        default_user = self.env.ref("base.default_user", raise_if_not_found=False)
        if default_user:
            protected.add(default_user.id)

        # Current user
        protected.add(self.env.user.id)

        # Admin/Settings group members (always protected by default)
        admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
        if admin_group:
            protected.update(admin_group.users.ids)

        # Explicitly excluded groups from config/wizard
        group_ids = list(exclude_group_ids or [])
        if group_ids:
            groups = self.env["res.groups"].browse(group_ids).exists()
            if groups:
                protected.update(groups.users.ids)

        # Explicitly excluded users
        user_ids = list(exclude_user_ids or [])
        if user_ids:
            protected.update(self.env["res.users"].browse(user_ids).exists().ids)

        return protected

    @api.model
    def _get_last_login_field(self):
        """Detect the best available last-login field on res.users.

        TODO (20.0): confirm login_date still exists on res.users in Odoo 20.0.
        The fallback list is intentionally conservative; extend only after source verification.
        """
        users_model = self.env["res.users"]
        for candidate in ("login_date", "last_login", "date_last_login"):
            if candidate in users_model._fields:
                return candidate
        return None

    @api.model
    def _get_last_login_value(self, user, field_name=None):
        """Return (datetime|None, source_label)."""
        field_name = field_name or self._get_last_login_field()
        if field_name:
            value = user[field_name]
            return value or False, field_name

        # Fallback: res.users.log (best-effort, defensive)
        # TODO (20.0): confirm res.users.log schema (create_uid/create_date) on Odoo 20.0.
        if "res.users.log" in self.env:
            log_model = self.env["res.users.log"]
            # Common schema: create_uid is the logged-in user; create_date is login datetime.
            if "create_uid" in log_model._fields:
                # sudo() is used only to read technical login logs for detection; no write is performed.
                log = log_model.sudo().search([("create_uid", "=", user.id)], order="id desc", limit=1)
                if log:
                    return log.create_date or False, "res.users.log"
        return False, "unavailable"

    @api.model
    def _is_never_logged_in_signal_reliable(self, field_name):
        # If we have a direct login field on res.users, False/None is a reliable "never logged in" signal in Odoo.
        # If no signal is available at all, we must not guess.
        return bool(field_name) or ("res.users.log" in self.env)

    @api.model
    def _get_dormant_reason(self, never_logged_in, days_inactive, threshold_days):
        if never_logged_in:
            return _("Never logged in")
        return _("Inactive for %s day(s) (threshold: %s)") % (days_inactive, threshold_days)

    def _get_candidate_users_domain(self):
        self.ensure_one()
        domain = [("active", "=", True)]
        if self.only_internal:
            domain.append(("share", "=", False))
        return domain

    def _prepare_line_vals(self, user, field_name, threshold_days, protected_ids):
        last_login, signal_source = self._get_last_login_value(user, field_name=field_name)
        never_logged_in = not bool(last_login)
        now = fields.Datetime.now()
        days_inactive = 0
        if last_login:
            delta = now - last_login
            days_inactive = max(delta.days, 0)

        is_dormant = False
        if never_logged_in and self.include_never_logged_in:
            is_dormant = True
        if (not never_logged_in) and self.include_inactive_since and days_inactive >= threshold_days:
            is_dormant = True

        if not is_dormant:
            return None, signal_source

        is_protected = user.id in protected_ids
        protection_reason = False
        if is_protected:
            protection_reason = self._get_protection_reason(user, protected_ids)

        reason = self._get_dormant_reason(never_logged_in, days_inactive, threshold_days)
        return {
            "selected": not is_protected,
            "user_id": user.id,
            "login": user.login,
            "name": user.name,
            "login_date": last_login or False,
            "days_inactive": days_inactive if not never_logged_in else 0,
            "never_logged_in": never_logged_in,
            "reason": reason,
            "is_protected": is_protected,
            "protection_reason": protection_reason,
        }, signal_source

    def _get_protection_reason(self, user, protected_ids):
        self.ensure_one()
        reasons = []
        root = self.env.ref("base.user_root", raise_if_not_found=False)
        public_user = self.env.ref("base.public_user", raise_if_not_found=False)
        default_user = self.env.ref("base.default_user", raise_if_not_found=False)
        admin_group = self.env.ref("base.group_system", raise_if_not_found=False)

        if root and user.id == root.id or user.id == 1:
            reasons.append(_("Superuser"))
        if public_user and user.id == public_user.id:
            reasons.append(_("Public user"))
        if default_user and user.id == default_user.id:
            reasons.append(_("Default template user"))
        if user.id == self.env.user.id:
            reasons.append(_("Current user"))
        if user.share:
            reasons.append(_("Portal/Shared user"))
        if admin_group and admin_group in user.groups_id:
            reasons.append(_("Administration/Settings group"))
        if self.exclude_user_ids and user in self.exclude_user_ids:
            reasons.append(_("Explicitly excluded user"))
        excluded_groups = self.exclude_group_ids & user.groups_id
        if excluded_groups:
            reasons.append(_("Excluded group: %s") % ", ".join(excluded_groups.mapped("display_name")[:3]))
        if not reasons and user.id in protected_ids:
            reasons.append(_("Protected"))
        return "; ".join(reasons)

    # -------------------------
    # Actions
    # -------------------------

    def action_compute_preview(self):
        self.ensure_one()
        if not self.include_never_logged_in and not self.include_inactive_since:
            raise UserError(_("Select at least one criterion: never logged in or inactive since threshold."))

        field_name = self._get_last_login_field()
        if not field_name and "res.users.log" not in self.env and self.include_inactive_since:
            # No reliable signal at all for last login; allow only never-logged-in mode if impossible?
            # We cannot determine "never logged in" reliably either without a signal.
            raise UserError(
                _("No reliable last-login signal was found on this Odoo database (missing login_date/res.users.log). "
                  "The cleanup cannot be computed safely.")
            )

        protected_ids = self._get_protected_user_ids(
            exclude_group_ids=self.exclude_group_ids.ids,
            exclude_user_ids=self.exclude_user_ids.ids,
        )

        domain = self._get_candidate_users_domain()
        users = self.env["res.users"].search(domain, order="name asc")
        line_commands = [(5, 0, 0)]
        signal_source = field_name or "res.users.log"
        now = fields.Datetime.now()

        for user in users:
            # Never propose protected users as selectable candidates, but show them if they match criteria
            # so the admin understands why they are excluded.
            last_login, used_source = self._get_last_login_value(user, field_name=field_name)
            signal_source = used_source or signal_source
            never_logged_in = not bool(last_login)
            days_inactive = 0
            if last_login:
                days_inactive = max((now - last_login).days, 0)

            is_dormant = False
            if never_logged_in and self.include_never_logged_in:
                is_dormant = True
            if (not never_logged_in) and self.include_inactive_since and days_inactive >= self.threshold_days:
                is_dormant = True
            if not is_dormant:
                continue

            is_protected = user.id in protected_ids or user.share
            # Also exclude current user's own record explicitly (already in protected_ids)
            reason = self._get_dormant_reason(never_logged_in, days_inactive, self.threshold_days)
            protection_reason = self._get_protection_reason(user, protected_ids) if is_protected else False
            line_commands.append((0, 0, {
                "selected": not is_protected,
                "user_id": user.id,
                "login": user.login or "",
                "name": user.name or "",
                "login_date": last_login or False,
                "days_inactive": days_inactive if not never_logged_in else 0,
                "never_logged_in": never_logged_in,
                "reason": reason,
                "is_protected": is_protected,
                "protection_reason": protection_reason or False,
            }))

        self.write({
            "line_ids": line_commands,
            "state": "preview",
            "last_signal_source": signal_source,
            "result_message": False,
            "csv_file": False,
            "csv_filename": False,
        })
        return self._action_reload()

    def action_export_csv(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No preview lines to export. Please compute the preview first."))

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            _("Name"),
            _("Login"),
            _("Last Login"),
            _("Days Inactive"),
            _("Never Logged In"),
            _("Reason"),
            _("Protected"),
            _("Protection Reason"),
            _("Selected"),
        ])
        for line in self.line_ids:
            writer.writerow([
                line.name or "",
                line.login or "",
                fields.Datetime.to_string(line.login_date) if line.login_date else "",
                line.days_inactive,
                "yes" if line.never_logged_in else "no",
                line.reason or "",
                "yes" if line.is_protected else "no",
                line.protection_reason or "",
                "yes" if line.selected else "no",
            ])

        content = output.getvalue().encode("utf-8-sig")
        filename = "dormant_users_preview_%s.csv" % fields.Date.today().strftime("%Y%m%d")
        self.write({
            "csv_file": base64.b64encode(content),
            "csv_filename": filename,
        })
        # TODO (20.0): confirm /web/content download URL pattern is still supported.
        return {
            "type": "ir.actions.act_url",
            "url": (
                "/web/content/?model=%s&id=%s&field=csv_file&filename_field=csv_filename&download=true"
                % (self._name, self.id)
            ),
            "target": "self",
        }

    def action_archive_selected(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No preview lines found. Please compute the preview first."))

        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("No users selected for archiving."))

        # Server-side re-check (never trust client selection)
        protected_ids = self._get_protected_user_ids(
            exclude_group_ids=self.exclude_group_ids.ids,
            exclude_user_ids=self.exclude_user_ids.ids,
        )
        eligible_users = self.env["res.users"].browse()
        skipped_users = self.env["res.users"].browse()
        skipped_reasons = []

        for line in selected_lines:
            user = line.user_id.exists()
            if not user:
                skipped_reasons.append(_("Missing user for line %s") % (line.id,))
                continue
            if user.id in protected_ids or user.share or not user.active:
                skipped_users |= user
                skipped_reasons.append(_("%s (%s): protected or not eligible") % (user.name, user.login or user.id))
                continue
            eligible_users |= user

        archived_users = self.env["res.users"].browse()
        if eligible_users:
            # Archive only (reversible). No unlink. No sudo required for admin users; run as current admin.
            eligible_users.write({"active": False})
            archived_users = eligible_users

        # Create audit log
        logins_snapshot = ", ".join(
            "%s:%s" % (u.id, (u.login or "").replace(",", " "))
            for u in archived_users
        )
        notes = []
        if skipped_reasons:
            notes.append(_("Skipped: %s") % " | ".join(skipped_reasons[:50]))
        notes.append(_("Signal source: %s") % (self.last_signal_source or self._get_last_login_field() or "unknown"))
        notes.append(_("Threshold days: %s") % self.threshold_days)

        self.env["ninassofts.dormant.user.log"].create({
            "executed_at": fields.Datetime.now(),
            "executed_by_id": self.env.user.id,
            "mode": "manual",
            "threshold_days": self.threshold_days,
            "candidate_count": len(self.line_ids),
            "archived_count": len(archived_users),
            "skipped_count": len(self.line_ids) - len(archived_users),
            "archived_user_ids": [(6, 0, archived_users.ids)],
            "archived_logins": logins_snapshot,
            "notes": "\n".join(notes),
            "company_id": self.env.company.id,
        })

        # Refresh lines to reflect current state
        archived_ids = set(archived_users.ids)
        for line in self.line_ids:
            if line.user_id.id in archived_ids:
                line.write({
                    "selected": False,
                    "reason": _("Archived by this action"),
                })
            elif line.user_id and not line.user_id.active:
                line.write({"selected": False})

        self.write({
            "state": "done",
            "result_message": _(
                "Archive completed.\nArchived: %(archived)s\nSkipped/Protected: %(skipped)s\nCandidates: %(candidates)s"
            ) % {
                "archived": len(archived_users),
                "skipped": len(self.line_ids) - len(archived_users),
                "candidates": len(self.line_ids),
            },
        })
        return self._action_reload()

    def action_reset_to_draft(self):
        self.ensure_one()
        self.write({
            "line_ids": [(5, 0, 0)],
            "state": "draft",
            "result_message": False,
            "csv_file": False,
            "csv_filename": False,
            "last_signal_source": False,
        })
        return self._action_reload()

    def _action_reload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    # -------------------------
    # Cron
    # -------------------------

    @api.model
    def _cron_archive_dormant_users(self):
        """Safe cron: archives dormant internal users using config parameters.

        - Disabled by default (cron record active=False).
        - Uses server-side protections.
        - Idempotent: already archived users are excluded.
        - Logs each run.
        """
        # sudo() is used only to read system config parameters for the cron context.
        icp = self.env["ir.config_parameter"].sudo()
        threshold_raw = icp.get_param(PARAM_THRESHOLD, default=str(DEFAULT_THRESHOLD_DAYS))
        try:
            threshold_days = int(threshold_raw)
        except (TypeError, ValueError):
            threshold_days = DEFAULT_THRESHOLD_DAYS
        if threshold_days < 1:
            threshold_days = DEFAULT_THRESHOLD_DAYS

        raw_group_ids = icp.get_param(PARAM_EXCLUDE_GROUP_IDS, default="")
        exclude_group_ids = []
        if raw_group_ids:
            for part in raw_group_ids.split(","):
                part = part.strip()
                if part.isdigit():
                    exclude_group_ids.append(int(part))
        if not exclude_group_ids:
            admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
            exclude_group_ids = admin_group.ids if admin_group else []

        # Ensure admin group is always excluded
        admin_group = self.env.ref("base.group_system", raise_if_not_found=False)
        if admin_group and admin_group.id not in exclude_group_ids:
            exclude_group_ids.append(admin_group.id)

        wizard = self.create({
            "threshold_days": threshold_days,
            "include_never_logged_in": True,
            "include_inactive_since": True,
            "only_internal": True,
            "exclude_group_ids": [(6, 0, list(set(exclude_group_ids)))],
            "exclude_user_ids": [(6, 0, [])],
            "dry_run": True,
            "state": "draft",
        })
        # Compute candidates (dry-run)
        field_name = wizard._get_last_login_field()
        protected_ids = wizard._get_protected_user_ids(
            exclude_group_ids=wizard.exclude_group_ids.ids,
            exclude_user_ids=[],
        )
        domain = wizard._get_candidate_users_domain()
        users = self.env["res.users"].search(domain, order="name asc")
        now = fields.Datetime.now()
        candidates = self.env["res.users"].browse()
        for user in users:
            last_login, _source = wizard._get_last_login_value(user, field_name=field_name)
            never_logged_in = not bool(last_login)
            days_inactive = max((now - last_login).days, 0) if last_login else 0
            is_dormant = never_logged_in or (days_inactive >= threshold_days)
            if not is_dormant:
                continue
            if user.id in protected_ids or user.share or not user.active:
                continue
            candidates |= user

        archived_users = self.env["res.users"].browse()
        if candidates:
            candidates.write({"active": False})
            archived_users = candidates

        logins_snapshot = ", ".join(
            "%s:%s" % (u.id, (u.login or "").replace(",", " "))
            for u in archived_users
        )
        self.env["ninassofts.dormant.user.log"].create({
            "executed_at": fields.Datetime.now(),
            "executed_by_id": self.env.user.id,
            "mode": "cron",
            "threshold_days": threshold_days,
            "candidate_count": len(candidates),
            "archived_count": len(archived_users),
            "skipped_count": 0,
            "archived_user_ids": [(6, 0, archived_users.ids)],
            "archived_logins": logins_snapshot,
            "notes": _("Cron run. Signal source: %s. Excluded groups: %s") % (
                field_name or "res.users.log/fallback",
                ",".join(str(g) for g in sorted(set(exclude_group_ids))),
            ),
            "company_id": self.env.company.id,
        })
        return True


class NinassoftsDormantUserCleanupWizardLine(models.TransientModel):
    _name = "ninassofts.dormant.user.cleanup.wizard.line"
    _description = "Dormant User Cleanup Wizard Line"
    _order = "is_protected asc, never_logged_in desc, days_inactive desc, name asc"

    wizard_id = fields.Many2one(
        comodel_name="ninassofts.dormant.user.cleanup.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    selected = fields.Boolean(
        string="Select",
        default=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="User",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    login = fields.Char(string="Login", readonly=True)
    name = fields.Char(string="Name", readonly=True)
    login_date = fields.Datetime(string="Last Login", readonly=True)
    days_inactive = fields.Integer(string="Days Inactive", readonly=True)
    never_logged_in = fields.Boolean(string="Never Logged In", readonly=True)
    reason = fields.Char(string="Reason", readonly=True)
    is_protected = fields.Boolean(string="Protected", readonly=True)
    protection_reason = fields.Char(string="Protection Reason", readonly=True)
