{
    "name": "Unique Applicant Refuse Reason Name",
    "version": "17.0.1.0.0",
    "category": "Human Resources",
    "summary": "Prevent duplicate applicant refuse reason names",
    "description": """
Unique Applicant Refuse Reason Name
===================================
This module prevents duplicate refuse reasons in Recruitment.

Key features:
- Blocks duplicate refuse reason names (case-insensitive, trimmed)
- Ignores empty names
- Checks archived reasons defensively
- Shows a clear validation error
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
    "auto_install": False,
}
