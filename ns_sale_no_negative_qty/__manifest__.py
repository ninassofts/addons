{
    "name": "Block Negative Quantity on Sales",
    "version": "17.0.1.0.0",
    "category": "Sales",
    "summary": "Block sales order confirmation when a product line has zero or negative quantity",
    "description": """
Block Negative Quantity on Sales
================================
This module prevents confirming a sales order when any product line has a quantity
less than or equal to zero.

Features:
- Company-dependent setting in Sales settings to enable or disable the control.
- Clear blocking message listing the offending lines at confirmation time.
- Section and note lines are ignored.
- Standard behavior is preserved when the setting is disabled.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "sale_management"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
