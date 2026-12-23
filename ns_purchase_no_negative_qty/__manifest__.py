{
    "name": "Block Negative Quantity on Purchases",
    "version": "18.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Block purchase order confirmation when a product line has a negative or zero quantity",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 29.0,
    "currency": "EUR",
    "depends": ["base", "purchase"],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
