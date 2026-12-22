{
    "name": "Stale Pricelist Cleanup",
    "version": "20.0.1.0.0",
    "category": "Sales",
    "summary": "Preview and archive stale pricelists safely",
    "description": (
        "Dry-run cleanup wizard for stale product.pricelist records. "
        "Preview candidates with no recent confirmed sales order, export CSV, "
        "archive selected pricelists, and keep an audit log."
    ),
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "product", "sale"],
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
