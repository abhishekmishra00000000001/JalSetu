# JalSetu API reference

All paths are relative to the Django host. Keep the trailing slash. In the examples, IDs and payloads are illustrative. Substitute IDs from your own database. Use JSON for application request bodies and `Accept: application/json` when you want JSON responses. Dates use `YYYY-MM-DD`, and response times use `HH:MM:SS`. Decimal fields serialized by the resource serializers are strings in JSON. Summary fields returned directly by views can be JSON numbers.

## Authentication and common responses

- **Public** routes allow anonymous reads.
- **Authenticated** routes require a valid session for browser clients. Pump logs additionally apply the visibility and creation rules below.
- **Official or admin** means a member of the `official` or `admin` group, a staff user, or a superuser.
- Operators use the `operator` group. Where assignment checks apply, the user needs an active operator assignment to the pump's scheme.

For browser sessions, first call `GET /api/auth/csrf/` and retain the `csrftoken` cookie. Send its value as `X-CSRFToken` on the session login POST, along with the cookie. Retain the session cookie after login and use the current CSRF cookie value for subsequent unsafe requests, including logout. For cross-origin browser requests, the browser must include cookies and Django's CSRF origin checks still apply. Local Vite proxies `/api` through the frontend origin.

| Method and path | Access | Contract |
| --- | --- | --- |
| `GET /api/` | Public | DRF router index. Returns links to the district, scheme, and pump-log collections. Each linked resource applies its own permissions. |
| `GET /api/auth/csrf/` | Public | Sets a CSRF cookie and returns `200` with a `detail` message. |
| `GET /api/auth/session/` | Public | Returns `200` with `is_authenticated: false` for a guest, or the signed-in user payload. |
| `POST /api/auth/session/` | Public with CSRF | Login accepts `username` and `password`, with optional `action: "login"`. Returns `200` with the user payload or `400` for incorrect credentials. Send `{"action":"logout"}` to end the session and receive `200` with `is_authenticated: false`. |

The signed-in user payload contains `id`, `username`, `is_authenticated`, `roles` (group names), and `is_staff`.

Successful reads and updates generally return `200`, creates return `201`, and deletes return `204` with an empty body. Validation failures usually return `400` with a field-keyed object or a `detail` message. Permission and CSRF failures can return `403`. The session view's CSRF rejection can be a Django HTML response. Missing or out-of-scope objects return `404` where the view performs an object lookup. Unsupported methods return `405`. Collection endpoints return arrays, including an empty array when no records match.

## Districts and schemes

| Method and path | Access | Contract |
| --- | --- | --- |
| `GET /api/districts/` | Public | List districts in name order. No query filters. |
| `GET /api/districts/{id}/` | Public | Retrieve one district by ID. |
| `GET /api/schemes/` | Public | List schemes. Optional `district` filters by numeric district ID. |
| `GET /api/schemes/{id}/` | Public | Retrieve one scheme. The optional `district` filter also applies to this lookup, so a mismatch returns `404`. |

A district has `id`, `name`, `code`, `latitude`, `longitude`, and `scheme_count`. A scheme has `id`, `name`, `district` (ID), `district_name`, `latitude`, `longitude`, `command_area_ha`, `source_type`, `operator_name`, `preferred_language`, and `pump_count`.

Illustrative request: `GET /api/schemes/?district=1`. A nonnumeric district filter returns `400`. An unknown numeric district ID returns an empty list on the collection.

## Schedules

| Method and path | Access | Contract |
| --- | --- | --- |
| `GET /api/schemes/{scheme_id}/schedule/` | Public | List saved schedule rows. Optional `from` and `to` are inclusive date filters. |
| `GET /api/schemes/{scheme_id}/schedule/generate/` | Public | Same saved schedule listing and filters. Both URLs use the same view. |
| `POST /api/schemes/{scheme_id}/schedule/generate/` | Official or admin | Generate and save an advisory schedule. |
| `POST /api/schemes/{scheme_id}/schedule/` | Official or admin | Same schedule generation behavior. |

For generation, pass optional `start_date` (defaults to today in Django's configured timezone) and `days` (integer, defaults to 7, range 1–30). Illustrative body:

```json
{"start_date":"2026-12-03","days":7}
```

The `201` response contains `scheme_id`, `start_date`, `end_date`, `optimized_cost`, `baseline_cost`, `savings_pct`, `unmet_volume_m3`, and `schedules`. Each schedule row has `id`, `scheme`, `pump`, `pump_name`, `date`, `start_time`, `end_time`, `planned_volume_m3`, `planned_cost`, `status`, and `reason`. Status values are `proposed`, `sent`, `acknowledged`, and `done`.

Invalid dates, an out-of-range day count, or a generation error such as missing forecast weather, unavailable tariff coverage, or no active pumps returns `400`. An unknown scheme returns `404`.

## Water balance

**`GET /api/schemes/{scheme_id}/water-balance/`** · Official or admin

Calculates and saves or updates the balance for the selected period, then returns it. Use `period=week` for seven days through today, `period=month` (default) for 30 days through today, or `period=YYYY-MM` for a calendar month. Optional `from` and `to` independently override the inclusive boundaries. The end must be on or after the start.

Illustrative request: `GET /api/schemes/1/water-balance/?period=week`.

The `200` response contains `id`, `scheme`, `scheme_name`, `period_start`, `period_end`, `pumped_m3`, `crop_need_m3`, `effective_rain_m3`, `delivered_est_m3`, `efficiency_pct`, and `deficit_m3`. Invalid periods or dates and calculation errors such as missing observed weather or crop seasons return `400`. An unknown scheme returns `404`.

## Alerts

| Method and path | Access | Contract |
| --- | --- | --- |
| `GET /api/alerts/` | Official or admin | List alerts. Combine the optional filters below. |
| `POST /api/alerts/{alert_id}/resolve/` | Official or admin | Marks an alert resolved. No request body is needed. Returns the updated alert with `200`, including on repeat calls, or `404` for an unknown alert. |

Filters are `district` (numeric district ID), `severity` (`info`, `warning`, `critical`), `type` (`leakage`, `overdraw`, `tail_end_deficit`, `pump_anomaly`, `missing_log`), and `resolved` (`true` or `false`, case-insensitive). Invalid filter values return `400`. Illustrative request: `GET /api/alerts/?severity=critical&resolved=false`.

An alert contains `id`, `scheme`, `scheme_name`, `pump`, `pump_name`, `type`, `severity`, `message`, `suggested_action`, `created_at`, and `resolved`. The scheme and pump references and names can be null.

## Pump logs

| Method and path | Access | Contract |
| --- | --- | --- |
| `GET /api/pump-logs/` | Authenticated | List visible pump logs. Optional filters: `scheme_id` (positive scheme ID), `from`, and `to` (`YYYY-MM-DD`). |
| `POST /api/pump-logs/` | Admin or assigned operator | Create a reading. Returns `201` with the saved log. |
| `GET /api/pump-logs/{id}/` | Authenticated | Retrieve a visible log. |
| `PUT /api/pump-logs/{id}/` | Authenticated | Replace fields on a visible log. |
| `PATCH /api/pump-logs/{id}/` | Authenticated | Update supplied fields on a visible log. |
| `DELETE /api/pump-logs/{id}/` | Authenticated | Delete a visible log. Returns `204`. |

Officials and admins can see every log. Operators can see logs for their actively assigned schemes. Other authenticated users get an empty list. Detail, update, and delete return `404` if the log is outside that queryset. The assignment check against the submitted pump is applied on **creation**. Updates use the visible-object lookup and the serializer accepts `pump` as a writable field.

For create and full update, provide an existing `pump` ID, `date`, non-negative `run_hours` (5 digits total, up to 2 decimal places), and non-negative `energy_kwh` (10 digits total, up to 2 decimal places). Optional `canal_level_m` is nullable and non-negative (7 digits total, up to 2 decimal places). Optional `source` accepts `manual`, `sms`, or `whatsapp`. New records default to `manual`. Validation errors return `400`, and a valid create request for an unauthorized pump returns `403`.

Illustrative create body:

```json
{"pump":1,"date":"2026-12-03","run_hours":"6.50","energy_kwh":"42.00"}
```

The serialized log includes those fields plus read-only `id`, `pump_name`, `scheme_id`, and `submitted_at`.

## Dashboard

**`GET /api/dashboard/summary/`** · Official or admin

Returns a global summary with no query filters. The `200` response includes:

- `district_count`, `scheme_count`, `pump_count`, and `open_alert_count`.
- `average_efficiency_pct` from the latest balance per scheme.
- `baseline_cost_30d`, `optimized_cost_30d`, and `estimated_savings_30d` from the latest qualifying schedule run per scheme. Qualifying runs have a period end on or after today minus 30 days.
- `top_loss_schemes` (up to five entries) and `scheme_performance` (one entry per scheme with a balance). Both include `scheme_id`, `scheme`, `district`, `loss_estimate_m3`, and `efficiency_pct`. The performance list also includes `district_id`.

## Copilot

Both endpoints require an official or admin session for browser clients.

### `POST /api/copilot/chat/`

Ask a grounded question. Send `message` (required, nonblank, up to 2,000 characters), optional `session_id` (up to 100 characters, blank allowed), and optional `history` (up to 12 objects with a `role` of `user` or `assistant` and string `content`). History content is truncated to 4,000 characters per item.

Illustrative body: `{"message":"Which schemes have open alerts?"}`.

Returns `200` with `answer`, `mode` (`offline` or `model`), `results`, `chart` (can be null), and `session_id`. Model responses also include `sources`. The ID is echoed when provided and otherwise generated. Send any needed conversation history on each request. Invalid input returns `400`.

### `POST /api/copilot/report/`

Build a Markdown audit report from stored records. Supply exactly one of `scheme_id` (integer at least 1) or `district` (nonblank string up to 120 characters, resolved by ID, code, or unambiguous name). Optional `period` accepts `week`, `month` (default), or `YYYY-MM`, with the same time windows as the water-balance endpoint.

Illustrative body: `{"scheme_id":1,"period":"week"}`.

Returns `200` with `scope`, `period` (an object with `start` and `end`), `markdown`, `balance_count`, and `alert_count` (unresolved alerts in scope and period). Invalid input and unknown scope return `400`.

## Messaging

### `POST /api/messaging/simulate/`

Official or admin. Send `scheme_id`, `body` in the log format below, and optional `channel` (`sms` by default or `whatsapp`). The simulator records the reading and uses the console outbox for the confirmation.

Illustrative body: `{"scheme_id":1,"channel":"sms","body":"LOG P1 6.5 42 3.2"}`.

Returns `201` with `log` (the serialized pump log) and `confirmation` (the serialized outbound message). Invalid channels or log readings return `400`. An unknown scheme returns `404`.

### `POST /api/messaging/inbound/`

Accepts `Body` or `body` for the reading, `From` or `phone` for the sender, and optional `channel` (`sms` or `whatsapp`). If channel is omitted, a `whatsapp:` sender prefix selects WhatsApp and other senders default to SMS.

- An operator session must supply `scheme_id` for an active assignment. The API takes the sender identity from that scheme's operator phone or the signed-in username.
- An official or admin session can supply `scheme_id` to select an existing scheme. Without a scheme selection, the sender phone must match exactly one scheme's configured operator phone after normalization.
- Other callers, including anonymous webhook clients, must send a valid `X-Twilio-Signature`. Send form fields as signed by Twilio. Verification uses `TWILIO_AUTH_TOKEN`, the exact external callback URL configured in `MESSAGING_WEBHOOK_URL` (or Django's absolute request URL when unset), and the sorted form fields. Reverse-proxy deployments can configure the external URL so it matches the URL Twilio signed.

Log syntax is `LOG <pump-code> <run-hours> <energy-kWh> [canal-level-m]`. The code must resolve to exactly one pump in the scheme. Values are non-negative with up to two decimal places. Run hours are at most 24, energy at most `99999999.99` kWh, and canal level at most `99999.99` m. The reading is dated using Django's local date.

Returns `201` with `log` and `confirmation`. The confirmation uses the configured backend and can have status `failed` even when the reading was saved. Invalid channel, log format, or phone/pump resolution returns `400`. Missing assignment or invalid signature returns `403`. An unknown scheme selected by an official or admin returns `404`.

### `GET /api/messaging/outbox/`

Official or admin. Returns the latest 100 inbound and outbound messages in descending creation order, with no query filters. Each message contains `id`, `direction` (`in` or `out`), `phone`, `channel` (`console`, `sms`, or `whatsapp`), `body`, `status` (`pending`, `sent`, `failed`, or `received`), and `created_at`.
