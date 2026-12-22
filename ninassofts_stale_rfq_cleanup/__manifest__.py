# -*- coding: utf-8 -*-
# TODO 20.0: Best-effort port from 18.0. Validate against Odoo 20 source/runtime before publishing.
# - Verify purchase.order field names (user_id, date_order, state, product_uom on lines).
# - Verify ir.cron schema and display_notification action params on Odoo 20.
# - Verify res.users group field names in tests (groups_id vs group_ids).
{
    "name": "Stale RFQ Cleanup",
    "summary": "Preview and cancel stale purchase RFQs in bulk (dry-run first)",
    "version": "20.0.1.0.0",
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
