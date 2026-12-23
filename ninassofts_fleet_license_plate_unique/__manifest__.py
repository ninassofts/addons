{
    "name": "Unique Fleet License Plate",
    "version": "16.0.1.0.0",
    "category": "Human Resources/Fleet",
    "summary": "Prevent duplicate vehicle license plates with a clear validation message",
    "description": """Prevents duplicate fleet vehicle license plates.

This module blocks creating or updating a vehicle when its license plate
is already used by another vehicle. Comparison is trimmed and case-insensitive.
Empty license plates are ignored.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "fleet"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
