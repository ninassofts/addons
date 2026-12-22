{
    "name": "Stale CRM Lost Reason Cleanup",
    "summary": "Preview and safely clean unused CRM lost reasons",
    "version": "20.0.1.0.0",
    "category": "CRM",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": [
        "base",
        "crm",
    ],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/cleanup_wizard_views.xml",
        "views/cleanup_log_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": [
        "static/description/banner.png",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
