{
    "name": "Unique Storage Category Name",
    "version": "17.0.1.0.0",
    "category": "Inventory",
    "summary": "Prevent duplicate storage category names within the same company",
    "description": """
Unique Storage Category Name
============================
This module prevents creating or renaming storage categories with duplicate names.

Key features:
- Case-insensitive and trimmed name comparison
- Scoped by company (same name allowed in different companies)
- Blocks duplicates when both categories have no company
- Ignores empty names defensively
- Friendly validation error message
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "stock"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
