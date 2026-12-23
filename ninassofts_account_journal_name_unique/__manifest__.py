{
    "name": "Unique Journal Name",
    "version": "16.0.1.0.0",
    "category": "Accounting",
    "summary": "Prevent duplicate account journal names.",
    "description": """
Unique Journal Name
===================

This module prevents duplicate names on account.journal.

Key features:
- Blocks duplicate journal names when journals are created or updated.
- Ignores empty journal names.
- Compares trimmed values, case-insensitively.
- Searches across archived journals (active_test=False) so a reactivated
  journal cannot collide with an archived one.
- Uses a Python constraint (no blocking SQL unique constraint at install), so
  existing databases that already contain duplicates can still install the module.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "account"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
