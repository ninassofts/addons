{
    "name": "Unique Working Schedule Name",
    "version": "16.0.1.0.0",
    "category": "Human Resources",
    "summary": "Prevent duplicate working schedule names",
    "description": """
Unique Working Schedule Name
============================

This module prevents creating or renaming working schedules (resource.calendar)
with duplicate names.

Key rules:
- Comparison is case-insensitive and ignores leading/trailing spaces.
- Empty names are ignored by this constraint.
- Archived schedules are also checked.
- Uniqueness is scoped by company: the same name is blocked within the same
  company or when both schedules have no company, but it is allowed across
  different companies.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "resource"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
