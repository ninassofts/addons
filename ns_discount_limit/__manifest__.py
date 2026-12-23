{
    "name": "Sale Discount Limit",
    "version": "16.0.1.0.0",
    "category": "Sales",
    "summary": "Block sale order confirmation when a discount exceeds the configured limit",
    "description": """
Sale Discount Limit
===================

This module lets you define a maximum allowed discount percentage for sale orders.
When the limit is exceeded, sale order confirmation is blocked with a clear error
message indicating the impacted line, the applied discount, and the configured limit.

Configuration
-------------
- Go to Sales > Configuration > Settings.
- Enable "Discount Limit".
- Set the maximum discount percentage.
- Optionally allow Sales Managers to exceed the limit.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 39.0,
    "currency": "EUR",
    "depends": ["base", "sale_management"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
