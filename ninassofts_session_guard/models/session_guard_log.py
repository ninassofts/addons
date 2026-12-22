import hashlib
from datetime import timedelta

from odoo import _, api, fields, models


def _session_guard_hash_session_ref(session_identifier):
    """Return a non-sensitive hash prefix for a session identifier.

    Never store or return the raw session identifier (SID).
    """
    if not session_identifier:
        return False
    return hashlib.sha256(session_identifier.encode("utf-8")).hexdigest()[:16]


class SessionGuardLog(models.Model):
    _name = "ninassofts.session.guard.log"
    _description = "Session Guard Audit Log"
    _order = "occurred_at desc, id desc"
    _rec_name = "display_name"

    display_name = fields.Char(compute="_compute_display_name", store=False)
    user_id = fields.Many2one(
        "res.users",
        string="Target User",
        required=True,
        index=True,
        ondelete="cascade",
        readonly=True,
    )
    actor_user_id = fields.Many2one(
        "res.users",
        string="Actor",
        index=True,
        ondelete="set null",
        readonly=True,
    )
    actor_kind = fields.Selection(
        [
            ("system", "System"),
            ("admin", "Admin"),
            ("user", "User"),
            ("cron", "Cron"),
        ],
        string="Actor Type",
        required=True,
        default="system",
        index=True,
        readonly=True,
    )
    reason = fields.Selection(
        [
            ("idle_timeout", "Idle Timeout"),
            ("admin_force", "Admin Force Logout"),
            ("admin_revoke", "Admin Revoke"),
            ("self", "Self"),
        ],
        string="Reason",
        required=True,
        index=True,
        readonly=True,
    )
    ip_address = fields.Char(string="IP Address", readonly=True)
    user_agent = fields.Char(string="Device / User Agent", readonly=True)
    session_ref = fields.Char(
        string="Session Reference",
        help="Non-sensitive hashed/truncated session reference. Never the raw SID.",
        readonly=True,
    )
    occurred_at = fields.Datetime(
        string="Occurred At",
        required=True,
        default=fields.Datetime.now,
        index=True,
        readonly=True,
    )
    result = fields.Selection(
        [("done", "Done"), ("failed", "Failed"), ("skipped", "Skipped")],
        string="Result",
        required=True,
        default="done",
        readonly=True,
    )
    details = fields.Text(string="Details", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        readonly=True,
        index=True,
    )

    @api.depends("user_id", "reason", "occurred_at")
    def _compute_display_name(self):
        for rec in self:
            user_name = rec.user_id.display_name or _("Unknown")
            reason = rec.reason or ""
            ts = fields.Datetime.to_string(rec.occurred_at) if rec.occurred_at else ""
            rec.display_name = f"{user_name} - {reason} - {ts}"

    @api.model
    def _log_event(
        self,
        *,
        target_user,
        actor_user=None,
        actor_kind="system",
        reason,
        ip_address=False,
        user_agent=False,
        session_identifier=False,
        session_ref=False,
        result="done",
        details=False,
    ):
        """Create an audit log entry. Uses sudo() internally for reliability.

        The session identifier is hashed before storage; raw SID is never stored.
        A precomputed ``session_ref`` (already hashed/truncated) may be provided
        when the raw SID is not available (Strategy B).
        """
        vals = {
            "user_id": target_user.id,
            "actor_user_id": actor_user.id if actor_user else False,
            "actor_kind": actor_kind,
            "reason": reason,
            "ip_address": ip_address or False,
            "user_agent": (user_agent or "")[:512] or False,
            "session_ref": session_ref or _session_guard_hash_session_ref(session_identifier),
            "occurred_at": fields.Datetime.now(),
            "result": result,
            "details": details or False,
            "company_id": target_user.company_id.id if target_user.company_id else self.env.company.id,
        }
        # sudo(): audit log creation is a technical operation; access is controlled by
        # ACL (admin read-only) and by callers performing explicit permission checks.
        return self.sudo().create(vals)

    @api.model
    def cron_session_guard_purge_logs(self):
        """Purge old audit logs based on retention setting. Batched and bounded."""
        ICP = self.env["ir.config_parameter"].sudo()
        retention_days = int(ICP.get_param("ninassofts_session_guard.log_retention_days", "180") or 0)
        if retention_days <= 0:
            return 0
        cutoff = fields.Datetime.now() - timedelta(days=retention_days)
        # Bounded batch to avoid long transactions.
        logs = self.sudo().search([("occurred_at", "<", cutoff)], limit=1000, order="id asc")
        count = len(logs)
        if logs:
            logs.unlink()
        return count
