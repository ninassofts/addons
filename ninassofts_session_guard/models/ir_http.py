import logging

from odoo import http, models
from odoo.http import request

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint):
        """Check Session Guard idle timeout after successful authentication.

        Odoo 18.0 Strategy A: hook after super()._authenticate() (post-auth), when
        request.session.uid is known. This follows the common OCA pattern used by
        auth_session_timeout for 18.0.

        TODO verify 18.0: confirm _authenticate is the preferred hook vs _pre_dispatch
        for this use case on all supported routes (web, rpc, http). Current choice is
        conservative and matches OCA server-auth 18.0.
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
