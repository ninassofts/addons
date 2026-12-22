# -*- coding: utf-8 -*-
{
    "name": "Overdue Activity Cleanup",
    "version": "20.0.1.0.0",
    "category": "Productivity/Administration",
    "summary": "Preview and bulk-clean overdue activities safely",
    "description": (
        "Admin wizard to preview, export, mark done, or cancel overdue mail activities "
        "with dry-run and audit log.\n\n"
        "Porting note (20.0, best-effort): this build was ported from 18.0 without access "
        "to an Odoo 20 source/runtime in this workspace. Validate mail.activity APIs "
        "(action_feedback/action_done), cron fields, access-control helpers, and view "
        "behavior on Odoo 20 before publishing."
    ),
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 12.0,
    "currency": "EUR",
    "depends": ["base", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "views/cleanup_wizard_views.xml",
        "views/cleanup_log_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
