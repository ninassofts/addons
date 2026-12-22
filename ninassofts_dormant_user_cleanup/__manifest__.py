{
    "name": "Dormant User Cleanup - License & Security Hygiene",
    "version": "17.0.1.0.0",
    "category": "Administration",
    "summary": "Audit and archive dormant internal users safely (dry-run, CSV export, audit log)",
    "description": """
Dormant User Cleanup (ninassofts)
=================================
Identify internal users who never logged in or have been inactive for a configurable
number of days. Preview candidates (dry-run), export CSV, and archive selected users
safely. Includes optional cron (disabled by default) and an audit log.

Security: admin-only (Settings/Administration), server-side protections, no deletion.
""",
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base"],
    "data": [
        "security/ir.model.access.csv",
        "views/dormant_user_cleanup_wizard_views.xml",
        "views/dormant_user_log_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
