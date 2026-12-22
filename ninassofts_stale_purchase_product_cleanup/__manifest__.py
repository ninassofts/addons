# -*- coding: utf-8 -*-
{
    # TODO 20.0: best-effort port from 18.0; validate on a real Odoo 20 runtime
    # (ORM signatures, action groups behavior, purchase/product APIs, cron, mail-less flows).
    "name": "Stale Purchase Product Cleanup",
    "summary": "Preview and archive purchasable products with no recent confirmed purchases (20.0 best-effort)",
    "version": "20.0.1.0.0",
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
