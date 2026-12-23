{
    "name": "Unique Product Category Name",
    "version": "19.0.1.0.0",
    "category": "Inventory",
    "summary": "Prevent duplicate product category names with a clear validation message",
    "description": """Prevents duplicate product category names.

This module blocks creating or updating a product category when its name
is already used by another category. Comparison is trimmed and case-insensitive.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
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
    "auto_install": False,
}
