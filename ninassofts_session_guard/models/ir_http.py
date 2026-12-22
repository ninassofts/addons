import logging

from odoo import http, models
from odoo.http import request

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint):
        """Check Session Guard idle timeout after successful authentication.

        Odoo 20.0 Strategy A (best-effort): hook after super()._authenticate() (post-auth),
        when request.session.uid is known. This follows the proven 18.0/19.0 Strategy A
        pattern. Odoo 20.0 introduces ResSession in the session/device area; the auth
        flow may involve ResSession checks that affect when/how this hook should run.

        TODO verify 20.0 (CRITICAL): confirm _authenticate(cls, endpoint) signature in
        Odoo 20.0 and that this hook is invoked for all relevant route types (web, rpc,
        http). If 20.0 changed the preferred hook or signature, adapt accordingly.
        TODO verify 20.0: confirm interaction with ResSession (new class in res_device.py)
        — e.g. whether ResSession validation happens before/after _authenticate and
        whether an expired/revoked ResSession already blocks the request.
        """
        result = super()._authenticate(endpoint=endpoint)
        try:
            if (
                request
                and getattr(request, "session", None)
                and request.session.uid
                and request.env
                and request.env.user
            ):
                user = request.env.user
                # Do not block public/superuser sessions; only enforce for real users.
                if not user._is_public() and not user._is_superuser():
                    user._session_guard_check_request()
        except http.SessionExpiredException:
            # Expected when idle timeout is reached: propagate to force login.
            raise
        except Exception:
            # Fail-open to avoid accidental lockout on unexpected errors.
            _logger.exception("Session Guard: unexpected error during idle-timeout check")
        return result
