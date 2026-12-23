{
    "name": "Unique Equipment Category Name",
    "version": "20.0.1.0.0",
    "category": "Maintenance",
    "summary": "Prevent duplicate equipment category names (case-insensitive, trimmed)",
    "description": """
Unique Equipment Category Name
==============================

This module prevents creating or renaming maintenance equipment categories
with duplicate names. Comparison is case-insensitive and ignores leading/trailing
spaces. Empty names are ignored by this constraint (standard required rules apply).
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
