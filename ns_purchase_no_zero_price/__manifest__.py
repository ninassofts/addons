{
    "name": "Block Zero Price on Purchases",
    "version": "17.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Block purchase order confirmation when a product line has zero or negative unit price.",
    "description": """
Block Zero Price on Purchases
=============================

This module prevents confirming a purchase order when any product line has a unit price
set to zero or a negative value.

Key features:
- Company-dependent setting in Purchase settings.
- Clear blocking message listing the offending lines.
- Section and note lines are ignored.
- Standard behavior remains unchanged when the setting is disabled.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "purchase"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
