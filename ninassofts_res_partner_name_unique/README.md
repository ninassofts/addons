# ninassofts_res_partner_name_unique

Module Odoo 18.0 qui empêche les doublons de noms de partenaires.

## Problème

Des fiches partenaires (clients / fournisseurs) dupliquées créent de la
confusion commerciale et comptable.

## Solution (V1)

Contrainte Python sur `res.partner.name` :

* comparaison après **trim** et **insensible à la casse** (`"Acme Corp"` ≃
  `"acme corp"` ≃ `"  Acme Corp  "`),
* noms vides (`None`, chaîne vide, blancs uniquement) ignorés,
* recherche défensive y compris parmi les partenaires **archivés**
  (`active_test=False`),
* message `UserError` clair et traduit,
* **aucune contrainte SQL unique à l'installation** (les doublons existants
  ne bloquent pas l'installation).

## Installation

```bash
odoo-bin -d <base> -i ninassofts_res_partner_name_unique
```

## Tests

```bash
odoo-bin -d <base> -i ninassofts_res_partner_name_unique --test-tags /ninassofts_res_partner_name_unique
```

## Limites connues

* Pas de fusion automatique de doublons (V1 OUT).
* Pas de contrainte SQL unique : les doublons déjà présents en base ne sont
  pas détectés à l'installation, seulement à la création/modification.

## Support

SinasSofts — ninassofts@gmail.com

Licence : OPL-1 — Prix : 15,00 EUR
