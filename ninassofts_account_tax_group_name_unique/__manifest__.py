{
    "name": "Unique Tax Group Name",
    "version": "17.0.1.0.0",
    "category": "Accounting",
    "summary": "Force l'unicité des noms de groupes de taxes",
    "description": "Empêche la création de groupes de taxes portant un nom déjà utilisé par un autre groupe de la même société. "
                   "La comparaison est insensible à la casse et ignore les espaces de début/fin. "
                   "Les noms vides sont ignorés. Les groupes archivés sont pris en compte. "
                   "Contrainte Python uniquement (aucune contrainte SQL à l'installation).",
    "author": "SinasSofts",
    "support": "ninassofts@gmail.com",
    "license": "OPL-1",
    "price": 15.0,
    "currency": "EUR",
    "depends": ["base", "account"],
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
