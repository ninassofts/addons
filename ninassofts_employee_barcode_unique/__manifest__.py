{
    "name": "Unique Employee Badge Barcode",
    "version": "16.0.1.0.0",
    "category": "Human Resources/Employees",
    "summary": "Prevent duplicate employee badge barcodes with a clear validation message",
    "description": """Prevents duplicate employee badge/barcode values.

This module blocks creating or updating an employee when its badge barcode
is already used by another employee. Empty barcodes are ignored.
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
