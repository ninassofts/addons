import logging

from odoo import http, models
from odoo.http import request

_logger = logging.getLogger(__name__)


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint):
        """Check Session Guard revocation/idle timeout after successful authentication.

        Odoo 16.0 Strategy B: DB-first, store-agnostic. Hook after super()._authenticate()
        when request.session.uid is known. This follows the common OCA pattern
        (auth_session_timeout exists in 16/17) of checking session validity post-auth.

        TODO verify 16.0: confirm _authenticate(cls, endpoint) is the safest hook vs _pre_dispatch /
        _dispatch for all route types (web, jsonrpc, http) on Odoo 16.0 source.
        TODO verify 16.0: confirm http.SessionExpiredException behavior/handling on 16.0.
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
                # Do not block public/superuser/unauthenticated sessions.
                if not user._is_public() and not user._is_superuser():
                    user._session_guard_check_request()
        except http.SessionExpiredException:
            # Expected when idle timeout/revocation is reached: propagate to force login.
            raise
        except Exception:
            # Fail-open to avoid accidental lockout on unexpected errors.
            _logger.exception("Session Guard: unexpected error during session check")
        return result
