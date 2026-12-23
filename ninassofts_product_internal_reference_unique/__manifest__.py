{
    "name": "Unique Product Internal Reference",
    "version": "16.0.1.0.0",
    "category": "Inventory",
    "summary": "Block duplicate internal references on products",
    "description": """
Unique Product Internal Reference
=================================

This module prevents duplicate internal references (default_code) on products.

Key features:
- Blocks duplicate internal references on product templates and variants.
- Ignores empty internal references.
- Compares trimmed exact values to avoid accidental duplicates.
- Uses a Python constraint (no blocking SQL constraint at install), so existing
  databases with duplicates can still install the module.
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
