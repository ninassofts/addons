# Porting Notes - Odoo 20.0 (Best-effort)

- **Source:** `build/18.0/ninassofts_overdue_activity_cleanup`
- **Target:** `build/20.0/ninassofts_overdue_activity_cleanup`
- **Target version:** `20.0.1.0.0`
- **Status:** Best-effort port (NOT runtime-validated on Odoo 20 in this workspace)
- **Odoo 20 source code:** not available locally, so API signatures were not verified against Odoo 20 source.

## Adaptations applied
- Manifest version bumped to `20.0.1.0.0`.
- Kept metadata: `support=ninassofts@gmail.com`, `license=OPL-1`, `price=12.0 EUR`, `depends=['base','mail']`, `images=['static/description/banner.png']`, no `website`.
- Copied all module files from 18.0.
- Views already used modern `<list>` syntax and expression-based `invisible` (no `attrs`/`states`/`tree`) — kept as-is.
- Added best-effort TODO comments in Python/XML/tests.

## TODOs / validate on Odoo 20 before delivery
1. **`mail.activity` API:** confirm `action_feedback(feedback=...)` signature/behavior and whether `action_done()` exists/should be used on Odoo 20.
2. **Access API:** confirm `env.user.has_group('base.group_system')` is the supported call on Odoo 20 (vs `has_groups` naming/semantics in target codebase).
3. **Cron schema:** confirm `ir.cron` fields in `data/ir_cron.xml` (`model_id`, `state`, `code`, `interval_number`, `interval_type`, `active`, `user_id`) match Odoo 20.
4. **Savepoint:** confirm `self.env.cr.savepoint()` is the supported pattern on Odoo 20 (transaction/savepoint API changes).
5. **Web download action:** confirm `/web/content/?model=...&field=...&download=true` route is still valid on Odoo 20.
6. **View/widgets:** confirm `boolean_toggle`, `many2many_tags`, `optional`, expression `invisible` behave identically on Odoo 20.
7. **Run tests on Odoo 20** (required before claiming ready).

## Known risks (no 20.0 source verification)
- ORM/view/cron/mail API drift in Odoo 20 not verified.
- Module was not installed or tested on an Odoo 20 database in this workspace.
