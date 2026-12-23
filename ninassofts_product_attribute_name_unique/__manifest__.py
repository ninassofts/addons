{
    "name": "Unique Product Attribute Name",
    "version": "16.0.1.0.0",
    "category": "Inventory",
    "summary": "Prevent duplicate product attribute names (case-insensitive, trimmed)",
    "description": """
Unique Product Attribute Name
=============================

This module prevents creating or renaming product attributes with duplicate names.

Key features:
- Blocks duplicate attribute names on create and write
- Comparison is trimmed and case-insensitive
- Empty names are ignored by this rule
- Existing duplicates in the database are not blocked at installation (no SQL unique constraint)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "product"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
