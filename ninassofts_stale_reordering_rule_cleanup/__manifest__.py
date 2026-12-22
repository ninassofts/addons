{
    "name": "Stale Reordering Rule Cleanup",
    "version": "20.0.1.0.0",
    "category": "Inventory/Inventory",
    "summary": "Preview and archive stale reordering rules safely (20.0 best-effort)",
    "description": (
        "Dry-run cleanup wizard for stale stock.warehouse.orderpoint rules. "
        "Preview candidates, export CSV, archive selected rules, and keep an audit log. "
        "Best-effort port to Odoo 20.0: runtime validation required before publication "
        "(stock menu xmlids, orderpoint API, product type fields, and action groups)."
    ),
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "stock"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/cleanup_log_views.xml",
        "views/cleanup_wizard_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
