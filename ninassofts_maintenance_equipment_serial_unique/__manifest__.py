{
    "name": "Unique Maintenance Equipment Serial",
    "version": "20.0.1.0.0",
    "category": "Maintenance",
    "summary": "Prevent duplicate equipment serial numbers with a clear validation message",
    "description": """Prevents duplicate maintenance equipment serial numbers.

This module blocks creating or updating an equipment when its serial number
is already used by another equipment. Comparison is trimmed and case-insensitive.
Empty serial numbers are ignored.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "maintenance"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
