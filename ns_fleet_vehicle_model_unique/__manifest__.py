{
    "name": "Unique Fleet Vehicle Model Name",
    "version": "20.0.1.0.0",
    "category": "Fleet",
    "summary": "Prevent duplicate vehicle model names within the same brand",
    "description": """
Unique Fleet Vehicle Model Name
================================
This module prevents creating duplicate fleet vehicle models with the same
name under the same brand.

Key behavior:
- Comparison is case-insensitive and ignores leading/trailing spaces.
- Duplicates are blocked only within the same brand.
- Existing duplicates are not forced at install (Python constraint only).
- Archived records are considered defensively during duplicate checks.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "fleet"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
