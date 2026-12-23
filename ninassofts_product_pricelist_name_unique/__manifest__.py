{
    "name": "Unique Pricelist Name",
    "version": "18.0.1.0.0",
    "category": "Sales/Sales",
    "summary": "Prevent duplicate pricelist names with a clear validation message",
    "description": """Prevents duplicate product pricelist names.

This module blocks creating or updating a pricelist when its name
is already used by another pricelist. Comparison is trimmed and case-insensitive.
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
