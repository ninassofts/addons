{
    "name": "Unique Bank Name",
    "version": "16.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Prevent duplicate bank names with a clear validation message",
    "description": """Prevents duplicate bank names.

This module blocks creating or updating a bank when its name
is already used by another bank. Comparison is trimmed and case-insensitive.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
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
