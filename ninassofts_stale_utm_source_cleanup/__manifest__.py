{
    "name": "Stale UTM Source Cleanup",
    "version": "20.0.1.0.0",
    "category": "Marketing",
    "summary": "Preview and safely clean unused UTM sources with audit logging",
    "description": "Dry-run preview of stale utm.source records with no linked records, "
                   "safe cleanup with server-side recheck, CSV export, and audit log.",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "utm"],
    "data": [
        "security/ir.model.access.csv",
        "views/cleanup_log_views.xml",
        "views/cleanup_wizard_views.xml",
        "views/menus.xml",
        "data/cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
