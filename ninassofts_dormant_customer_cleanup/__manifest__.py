{
    "name": "NinasSofts Dormant Customer Cleanup",
    "version": "20.0.1.0.0",
    "category": "Sales",
    "summary": "Preview and archive dormant customers with no recent confirmed sales.",
    "description": (
        "Dry-run wizard to identify dormant customers and archive them safely with audit logging. "
        "Ported to Odoo 20.0 (best-effort, runtime validation pending)."
    ),
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/cleanup_log_views.xml",
        "views/cleanup_wizard_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
