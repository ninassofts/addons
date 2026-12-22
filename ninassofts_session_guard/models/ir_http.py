import logging

from odoo import http, models
from odoo.http import request

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint):
        """Check Session Guard idle timeout after successful authentication.

        Odoo 19.0 Strategy A: hook after super()._authenticate() (post-auth), when
        request.session.uid is known. This follows the common OCA pattern used by
        auth_session_timeout for 18.0 and is expected to remain compatible with 19.0.

        TODO verify 19.0: confirm _authenticate(cls, endpoint) signature and that this
        hook is invoked for all relevant route types (web, rpc, http) in Odoo 19.0.
        If 19.0 changed the preferred hook (e.g. _pre_dispatch / _authenticate on
        specific endpoint types), adapt accordingly. Current choice is conservative
        and mirrors the proven 18.0 Strategy A implementation.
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
