{
    "name": "Unique UoM Name",
    "version": "16.0.1.0.0",
    "category": "Inventory",
    "summary": "Prevent duplicate unit of measure names with a clear validation message",
    "description": """Prevents duplicate unit of measure names.

This module blocks creating or updating a unit of measure when its name
is already used by another unit of measure. Comparison is trimmed and
case-insensitive. No SQL unique constraint is added at install to avoid
breaking existing databases that may already contain duplicates.""",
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
