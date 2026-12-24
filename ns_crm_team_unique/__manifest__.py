{
    "name": "Unique Sales Team Name",
    "version": "18.0.1.0.0",
    "category": "Sales/CRM",
    "summary": "Prevent duplicate sales team names (case-insensitive, company-aware)",
    "description": """
Unique Sales Team Name
======================
This module prevents creating or renaming sales teams with duplicate names.

Key rules:
- Comparison is case-insensitive and ignores leading/trailing spaces.
- Empty names are ignored by the constraint.
- Archived teams are also checked to avoid accidental duplicates.
- In multi-company mode, the same name is allowed in different companies,
  but blocked within the same company or when one/both teams have no company.
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "sales_team"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
