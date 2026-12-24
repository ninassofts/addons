{
    "name": "Unique Product Attribute Value Name",
    "version": "19.0.1.0.0",
    "category": "Sales",
    "summary": "Prevent duplicate product attribute value names within the same attribute",
    "description": """
Unique Product Attribute Value Name
===================================
Prevents creating or renaming product attribute values when another value with the
same name already exists for the same attribute.

Key points:
- Case-insensitive comparison (spaces trimmed)
- Scoped per attribute (same name allowed under different attributes)
- Python constraint only (no SQL unique constraint at install)
- Archived values are considered to avoid reintroducing duplicates
""",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "product"],
    "data": [],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
}
