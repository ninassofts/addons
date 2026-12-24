{
    "name": "Unique Account Group Name",
    "version": "20.0.1.0.0",
    "category": "Accounting",
    "summary": "Prevent duplicate account group names (case-insensitive, per company)",
    "description": """
Unique Account Group Name
=========================

This module prevents creating or renaming account groups with duplicate names.

Key features:
- Case-insensitive comparison (trimmed)
- Scoped by company when company_id is present
- Ignores empty names
- Friendly validation error
- Python constraint only (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "account"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
