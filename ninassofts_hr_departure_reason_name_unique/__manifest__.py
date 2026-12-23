{
    "name": "Unique HR Departure Reason Name",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Employees",
    "summary": "Prevent duplicate HR departure reason names with a clear validation message",
    "description": """Prevents duplicate HR departure reason names.

This module blocks creating or updating a departure reason when its name
is already used by another reason. Comparison is trimmed and case-insensitive.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "hr"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
