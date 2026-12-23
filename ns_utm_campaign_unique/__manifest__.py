{
    "name": "Unique UTM Campaign Name",
    "version": "16.0.1.0.0",
    "category": "Marketing",
    "summary": "Prevent duplicate UTM campaign names (case-insensitive)",
    "description": """
Unique UTM Campaign Name
========================
Prevents duplicate UTM campaign names by enforcing a case-insensitive,
trimmed uniqueness check on campaign identifiers.

- Blocks duplicates even when names differ only by case or extra spaces
- Ignores empty names
- Checks across archived campaigns
- Friendly validation message
- No SQL unique constraint added at install (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "utm"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
