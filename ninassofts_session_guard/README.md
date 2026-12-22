# Session Guard (ninassofts_session_guard) — Odoo 20.0

**Status: Best-effort port (Strategy A) — runtime validation on Odoo 20.0 REQUIRED before publish/use.**

Ported from the validated 19.0 Strategy A build. Odoo 20.0 keeps `res.device` / `res.device.log` and `revoke()`, but also introduces a new `ResSession` model (detected in `res_device.py`). This port does **not** guess the ResSession API; it keeps Strategy A and flags all ResSession-sensitive points with `TODO verify 20.0`.

## What to validate on a real Odoo 20.0 instance (critical)

1. **ResSession interaction (CRITICAL):** confirm whether `res.device._revoke()` invalidates the corresponding `ResSession` record(s). If not, add an explicit ResSession revocation step in `_session_guard_revoke_device_logs()` / admin revoke / cron.
2. **`res.device._revoke()` behavior:** confirm signature and side effects match expectations (session store deletion, revoked flag, logout current).
3. **`ir.http._authenticate(cls, endpoint)` hook:** confirm signature and that it is invoked for web/rpc/http routes in 20.0; confirm interaction with any ResSession validation.
4. **`res.device.log` fields:** confirm `session_identifier`, `last_activity`, `revoked`, `ip_address`, browser/platform/device fields still exist and are populated.
5. **Settings view:** confirm `<app>/<block>/<setting>` layout and `//form` xpath anchor are valid in Odoo 20.0 `res.config.settings` view.
6. **User form view:** confirm `//header` and `//notebook` anchors on `base.view_users_form`.
7. **Cron:** confirm `ir.cron` fields (`numbercall` absent in modern Odoo is fine here; we use defaults) and model reference resolution.

## Install / test (once Odoo 20.0 runtime is available)

```bash
# from Odoo 20.0 source root
python odoo-bin -d <db> -i ninassofts_session_guard --stop-after-init --test-enable --test-tags=post_install
```

Manual smoke: enable in Settings > Session Guard, set global timeout, create a device/session, verify idle expiry + admin force logout + audit log + ResSession invalidation.

## Publish gate (per PRD Option A)

Do **not** publish 20.0 on the Apps Store until the critical ResSession/runtime checks above pass on a real Odoo 20.0 instance.
