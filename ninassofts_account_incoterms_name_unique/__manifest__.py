{
    "name": "Unique Incoterm Name",
    "version": "20.0.1.0.0",
    "category": "Accounting",
    "summary": "Prevent duplicate incoterm names with a clear validation message",
    "description": """Prevents duplicate incoterm names.

This module blocks creating or updating an incoterm when its name
is already used by another incoterm. Comparison is trimmed and case-insensitive.
Empty names are ignored. No SQL unique constraint is added at install to avoid
breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "account"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
