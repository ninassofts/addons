{
    "name": "Unique Partner Reference",
    "version": "20.0.1.0.0",
    "category": "Administration",
    "summary": "Prevent duplicate internal references on contacts",
    "description": """
Unique Partner Reference
========================
Prevents duplicate values in the Internal Reference (ref) field on contacts.

- Blocks creation or update when a partner reference is already used by another contact
- Ignores empty references
- Compares trimmed exact values
- Checks archived contacts as well
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
