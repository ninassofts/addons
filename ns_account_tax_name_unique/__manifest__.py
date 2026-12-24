{
    "name": "Unique Tax Name",
    "version": "19.0.1.0.0",
    "category": "Accounting",
    "summary": "Prevent duplicate tax names within the same company",
    "description": """
Unique Tax Name
===============
This module prevents creating or renaming taxes with duplicate names within the same company.

Key features:
- Blocks duplicate tax names in the same company (case-insensitive, trimmed)
- Ignores empty names
- Checks archived taxes defensively
- Allows the same tax name in different companies
    """,
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "account"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
