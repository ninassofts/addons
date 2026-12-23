{
    "name": "Unique Stock Location Barcode",
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "summary": "Prevent duplicate barcodes on stock locations with a clear validation message",
    "description": """Prevents duplicate stock location barcodes.

This module blocks creating or updating a stock location when its barcode
is already used by another location. Empty barcodes are ignored.
No SQL unique constraint is added at install to avoid breaking existing databases.""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "stock"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
