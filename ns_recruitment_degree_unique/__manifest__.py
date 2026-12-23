{
    "name": "Unique Recruitment Degree Name",
    "version": "19.0.1.0.0",
    "category": "Human Resources",
    "summary": "Prevent duplicate recruitment degree names (case-insensitive, trimmed)",
    "description": """
Unique Recruitment Degree Name
===============================
This module prevents duplicate recruitment degree names in Odoo Recruitment.

Features:
- Blocks duplicate degree names with a friendly error message
- Comparison is case-insensitive and ignores leading/trailing spaces
- Defensive check across archived records
- No SQL unique constraint added at install (safe on databases with existing duplicates)
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "hr_recruitment"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
