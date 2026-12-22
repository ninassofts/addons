# -*- coding: utf-8 -*-
{
    "name": "NinasSofts Stale Project Cleanup",
    "summary": "Preview and archive stale projects safely (dry-run, filters, CSV export, log).",
    "version": "17.0.1.0.0",
    "category": "Project",
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "project"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/stale_project_cleanup_log_views.xml",
        "wizard/stale_project_cleanup_wizard_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
