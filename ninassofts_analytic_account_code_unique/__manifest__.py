{
    "name": "Unique Analytic Account Code",
    "version": "16.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Prevent duplicate analytic account codes with a clear validation message",
    "description": """Prevents duplicate analytic account codes.

This module blocks creating or updating an analytic account when its code
is already used by another analytic account. Comparison is trimmed and case-insensitive.
Empty codes are ignored.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "analytic"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
