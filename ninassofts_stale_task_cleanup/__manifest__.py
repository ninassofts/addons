# -*- coding: utf-8 -*-
# TODO 20.0 (best-effort port from 18.0): validate against Odoo 20 source/runtime before publishing.
# - Verify project.task fields: date_last_stage_update, user_ids, stage_id.fold, active (archive behavior).
# - Verify ir.cron schema/fields on Odoo 20 (active, interval_*, user_id, model_id ref).
# - Verify translation API (_() vs self.env._) for Odoo 20.
# - Verify list view behavior and wizard target="new" on Odoo 20.
{
    "name": "NinasSofts Stale Task Cleanup",
    "summary": "Preview and archive stale project tasks safely (dry-run, filters, CSV export, log).",
    "version": "20.0.1.0.0",
    "category": "Project",
    "author": "ninassofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "project"],
    "data": [
        "security/ir.model.access.csv",
        "views/stale_task_cleanup_log_views.xml",
        "wizard/stale_task_cleanup_wizard_views.xml",
        "views/menus.xml",
        "data/ir_cron.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
