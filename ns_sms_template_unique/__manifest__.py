{
    "name": "Unique SMS Template Name",
    "version": "19.0.1.0.0",
    "category": "Marketing",
    "summary": "Prevent duplicate SMS template names (case-insensitive, trimmed)",
    "description": """
Unique SMS Template Name
========================
This module prevents creating or renaming SMS templates with duplicate names.

Key features:
- Case-insensitive and trimmed name comparison
- Ignores empty names
- Clear validation message on duplicates
- Defensive check across archived templates
- No SQL unique constraint at install (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "sms"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
