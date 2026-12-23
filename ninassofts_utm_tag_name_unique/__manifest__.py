{
    "name": "Unique UTM Tag Name",
    "version": "20.0.1.0.0",
    "category": "Marketing",
    "summary": "Prevent duplicate UTM tag names with a clear validation message",
    "description": """Prevents duplicate UTM tag names.

This module blocks creating or updating a UTM tag when its name
is already used by another tag. Comparison is trimmed and case-insensitive.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "utm"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
