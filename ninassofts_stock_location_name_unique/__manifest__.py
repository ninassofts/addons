{
    "name": "Nom d'emplacement unique",
    "version": "19.0.1.0.0",
    "category": "Inventory",
    "summary": "Rend le nom des emplacements de stock unique (insensible à la casse et aux espaces).",
    "description": """
Module qui ajoute une contrainte Python sur le champ ``name`` de ``stock.location`` :
deux emplacements ne peuvent pas partager le même nom, quelle que soit la casse ou les espaces autour.

- Pas de contrainte SQL unique à l'installation (les doublons existants sont tolérés).
- La contrainte s'applique aussi aux emplacements archivés (active_test = False).
- Les noms vides ou uniquement composés d'espaces sont ignorés.
- Message d'erreur clair et traduit.

Support : ninassofts@gmail.com
""",
    "author": "SinasSofts",
    "license": "OPL-1",
    "depends": ["base", "stock"],
    "images": ["static/description/banner.png"],
    "price": 15.0,
    "currency": "EUR",
    "support": "ninassofts@gmail.com",
    "data": [],
    "installable": True,
    "application": False,
}
