{
    "name": "Unique Partner Title Name",
    "version": "20.0.1.0.0",
    "category": "Sales/CRM",
    "summary": "Prevent duplicate partner titles (case-insensitive, trimmed)",
    "description": """
Unique Partner Title Name
=========================

This module prevents creating duplicate contact titles (res.partner.title)
with the same name.

Key features:
- Case-insensitive comparison (e.g. "Mr" and "mr" are considered duplicates)
- Trimmed comparison (leading/trailing spaces are ignored)
- Friendly validation message
- Safe for databases with existing duplicates (no SQL unique constraint at install)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
