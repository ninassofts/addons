{
    "name": "Dormant Vendor Cleanup",
    "summary": "Preview and archive dormant vendors with no recent confirmed purchase orders",
    "version": "20.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "purchase"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/log_views.xml",
        "views/wizard_views.xml",
        "views/menus.xml",
        "data/cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "description": (
        "Dry-run wizard to identify dormant vendors (no recent confirmed purchase orders) "
        "and archive them safely with audit logging and CSV export. "
        "Ported to Odoo 20.0 (best-effort, runtime validation pending)."
    ),
}
