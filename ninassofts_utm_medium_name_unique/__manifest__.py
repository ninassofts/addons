{
    "name": "Unique UTM Medium Name",
    "version": "18.0.1.0.0",
    "category": "Marketing",
    "summary": "Prevent duplicate UTM medium names with a clear validation message",
    "description": """Prevents duplicate UTM medium names.

This module blocks creating or updating a UTM medium when its name
is already used by another medium. Comparison is trimmed and case-insensitive.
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
