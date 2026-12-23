{
    "name": "Block Zero Price on Sales",
    "version": "16.0.1.0.0",
    "category": "Sales",
    "summary": "Block sale order confirmation when a product line has a zero or negative unit price",
    "description": """
Block Zero Price on Sales
=========================

This module prevents confirming a quotation when a product line has a unit price
set to zero or less. It helps avoid revenue loss caused by accidentally confirmed
zero-priced lines.

Configuration
-------------
- Go to Sales > Configuration > Settings.
- Enable "Block zero price on confirmation".

Behavior
--------
- When enabled, confirmation is blocked if any product line (sections and notes
  are ignored) has a unit price less than or equal to 0.
- The error message lists all offending lines so they can be corrected quickly.
- When disabled, Odoo's standard confirmation flow is unchanged.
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
