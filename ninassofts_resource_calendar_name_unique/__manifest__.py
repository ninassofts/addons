{
    "name": "Unique Working Schedule Name",
    "version": "19.0.1.0.0",
    "category": "Human Resources",
    "summary": "Prevent duplicate working schedule names with a clear validation message",
    "description": """Prevents duplicate working schedule (resource calendar) names.

This module blocks creating or updating a working schedule when its name
is already used by another schedule. Comparison is trimmed and case-insensitive.
Empty names are ignored. No SQL unique constraint is added at install to avoid
breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "resource"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
