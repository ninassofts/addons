{
    "name": "Unique Maintenance Stage Name",
    "version": "16.0.1.0.0",
    "category": "Maintenance",
    "summary": "Prevent duplicate maintenance stage names (case-insensitive, trimmed)",
    "description": """
Unique Maintenance Stage Name
=============================
This module prevents creating or renaming maintenance stages with duplicate names.

Key features:
- Case-insensitive duplicate detection
- Trims surrounding spaces before comparison
- Ignores empty names
- Friendly error message
- Defensive check across archived records
- No SQL unique constraint at install (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "maintenance"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
