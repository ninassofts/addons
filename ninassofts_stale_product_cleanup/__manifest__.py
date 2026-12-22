# -*- coding: utf-8 -*-
{
    "name": "Stale Product Cleanup",
    "version": "20.0.1.0.0",
    "category": "Sales",
    "summary": "Find and archive stale products that are no longer sold",
    "description": """
Stale Product Cleanup
=====================
Preview active, saleable products with no recent confirmed sales, then archive
them safely with a dry-run wizard, CSV export, and audit log.

Ported to Odoo 20.0 (best-effort). Validate ORM/view/cron APIs against the
target 20.0 source before production use.
""",
    "author": "ninassofts",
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
        "views/menu.xml",
        "data/cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
