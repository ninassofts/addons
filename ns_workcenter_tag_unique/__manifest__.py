{
    "name": "Unique Work Center Tag Name",
    "version": "20.0.1.0.0",
    "summary": "Prevent duplicate work center tag names (case-insensitive, trimmed)",
    "description": """
Unique Work Center Tag Name
===========================
This module prevents duplicate work center tag names in Manufacturing.

Key features:
- Case-insensitive duplicate detection
- Trimmed name comparison (leading/trailing spaces ignored)
- Friendly validation message
- Python-only constraint (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "category": "Manufacturing",
    "depends": ["base", "mrp"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
