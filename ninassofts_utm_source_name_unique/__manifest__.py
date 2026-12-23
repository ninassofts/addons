{
    "name": "Unique UTM Source Name",
    "version": "19.0.1.0.0",
    "category": "Marketing",
    "summary": "Prevent duplicate UTM source names with a clear validation message",
    "description": """Prevents duplicate UTM source names.

This module blocks creating or updating a UTM source when its name
is already used by another source. Comparison is trimmed and case-insensitive.
Empty names are ignored.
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
