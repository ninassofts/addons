# -*- coding: utf-8 -*-
{
    "name": "Stale RFQ Cleanup",
    "summary": "Preview and cancel stale purchase RFQs in bulk (dry-run first)",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "purchase"],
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
