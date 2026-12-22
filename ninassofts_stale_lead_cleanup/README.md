# Stale Lead Cleanup (ninassofts_stale_lead_cleanup)

Dry-run wizard for Odoo 20 CRM to preview and archive stale leads/opportunities safely.

> **Best-effort port (20.0):** this build was ported from the 18.0 module without access to an Odoo 20 runtime/source checkout in this environment. Validate on a real Odoo 20 instance before publishing.

## Features (V1)

- Preview stale `crm.lead` records (dry run, no changes).
- Filters: threshold (days), date basis (`Last Stage Update`, `Create Date`, `Last Write Date`), sales team, salesperson, stage, type (lead/opportunity/both).
- Safety: only active, non-won leads are eligible. Won leads are never touched.
- Archive action: sets `active=False` (reversible) after server-side recheck (active / not won / age / filters).
- CSV export of preview.
- Audit log (`Stale Lead Cleanup Logs`).
- Optional cron (disabled by default).

## Access

Restricted to Administration / Settings users (`base.group_system`).

## Configuration

No mandatory configuration.
Optional cron parameters (`ir.config_parameter`) when enabling the cron:

- `ninassofts_stale_lead_cleanup.threshold_days` (default: `90`)
- `ninassofts_stale_lead_cleanup.date_basis` (`date_last_stage_update`, `create_date`, `write_date`)

## Technical notes

- Odoo 20.0 target (best-effort port from 18.0).
- Views use `<list>` and expression-based `invisible`.
- No OWL / no custom assets / no website.
- No core modifications.
- Depends: `base`, `crm`.

## TODO / validation Odoo 20.0 (à vérifier sur source/runtime 20.0)

- Confirmer que `ir.actions.act_window._for_xml_id()` est disponible/inchangé en 20.0.
- Confirmer les champs CRM `crm.lead`: `date_last_stage_update`, `type`, `team_id`, `user_id`, `stage_id.is_won`, `active`.
- Confirmer la structure XML `ir.cron` (champs `model_id`, `state`, `code`, intervalles) en 20.0.
- Confirmer l'API de tests/cache (`invalidate_all()`, `invalidate_recordset()`) en 20.0.
- Exécuter l'installation, les tests, puis la désinstallation sur base vierge Odoo 20.

## Tests

Run Odoo tests for the module (from an Odoo 20 environment):

```bash
odoo-bin -d <db> -i ninassofts_stale_lead_cleanup --test-tags /ninassofts_stale_lead_cleanup
```

## License

OPL-1 - Copyright (c) ninassofts
Support: ninassofts@gmail.com
