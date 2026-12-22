# -*- coding: utf-8 -*-
{
    "name": "Stale Purchase Product Cleanup",
    "summary": "Preview and archive purchasable products with no recent confirmed purchases",
    "version": "16.0.1.0.0",
    "category": "Inventory/Purchase",
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "product", "purchase"],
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
}
