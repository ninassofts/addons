{
    "name": "Unique CRM Lost Reason Name",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "summary": "Prevent duplicate CRM lost reason names with a clear validation message",
    "description": """Prevents duplicate CRM lost reason names.

This module blocks creating or updating a lost reason when its name
is already used by another reason. Comparison is trimmed and case-insensitive.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "crm"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
