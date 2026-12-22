# Stale Lead Cleanup (ninassofts_stale_lead_cleanup)

Dry-run wizard for Odoo 16 CRM to preview and archive stale leads/opportunities safely.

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

- Odoo 16.0 views use `<tree>` and `attrs`-based visibility where needed.
- No OWL / no custom assets.
- No core modifications.

## Tests

Run Odoo tests for the module (from an Odoo 16 environment):

```bash
odoo-bin -d <db> -i ninassofts_stale_lead_cleanup --test-tags /ninassofts_stale_lead_cleanup
```

## License

OPL-1 - Copyright (c) ninassofts
Support: ninassofts@gmail.com
