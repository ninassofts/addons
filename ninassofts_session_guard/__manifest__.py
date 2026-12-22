{
    "name": "Session Guard",
    "version": "19.0.1.0.0",
    "category": "Administration/Session",
    "summary": "Session control for admins: inactivity timeout, force logout, active sessions and audit log.",
    "description": """
Session Guard (ninassofts)
==========================

Admin session control for Odoo.

Features (V1):
- Global inactivity timeout (minutes) with enable/disable kill-switch.
- Per-user inactivity timeout override.
- Force logout of a user's active sessions/devices from the user form.
- Active sessions/devices list (based on native res.device).
- Audit log for timeout/admin revocation events.

Strategy A (Odoo 19.0): reuses native res.device / res.device.log.
    """.strip(),
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 19.0,
    "currency": "EUR",
    "depends": ["base"],
    "images": ["static/description/banner.png"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/res_config_settings_views.xml",
        "views/res_users_views.xml",
        "views/session_views.xml",
        "views/session_log_views.xml",
        "views/menu.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
