{
    "name": "Purchase Order Approval",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Require manager approval before confirming large purchase orders",
    "description": "Blocks purchase order confirmation above a configurable amount until a Purchase Manager approves it. Includes approval request/approve/refuse buttons, chatter traceability, and company-dependent threshold in Purchase settings.",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 39.0,
    "currency": "EUR",
    "depends": ["base", "purchase", "mail"],
    "data": [
        "views/res_config_settings_views.xml",
        "views/purchase_order_views.xml"
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
