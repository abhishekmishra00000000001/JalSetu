# Pump Scheduling & Water Audit Copilot

A software-only MVP for planning pump schedules and auditing estimated water use for Odisha lift irrigation schemes. The demo uses synthetic data; it does not connect to IoT devices or field sensors.

## Current status

The repository includes the Django data model and APIs, weather ingestion, cost-aware schedule optimization, water audits and alerts, role-based access, a live React dashboard, a simulated operator messaging flow, and a grounded operations copilot with Markdown reports.

## Windows setup (PowerShell)

Install Python 3.11 or newer and Git. From the repository folder:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    Copy-Item .env.example .env

The project uses SQLite by default for local development. Edit .env and set DATABASE_URL to a PostgreSQL connection string when PostgreSQL is available. Example:

    DATABASE_URL=postgres://postgres:your-password@localhost:5432/pumpcopilot

Create the local database tables and start Django:

    python manage.py migrate
    python manage.py runserver

Open http://127.0.0.1:8000/admin/ for Django admin. Create an administrator with:

    python manage.py createsuperuser

## Project layout

- config/ — Django settings and entry points
- apps/core/ — districts, schemes, pumps, crops, and tariffs
- apps/data_ingest/ — weather and external data ingestion
- apps/scheduler/ — crop demand and pump scheduling
- apps/audit/ — water balance and anomaly review
- apps/copilot/ — question answering and reporting
- apps/messaging/ — operator messages and outbox
- apps/api/ — REST API

## Configuration

Copy .env.example to .env. Never commit .env or real credentials. DATABASE_URL is optional; if omitted, Django uses a local SQLite database.

## Demo data and limitations

Generate or refresh the Phase 1 synthetic dataset after running migrations:

    python scripts/generate_dummy_data.py

The command creates three demo districts, nine demo schemes, pumps, paddy crop seasons and coefficients, a tariff, and 90 days of synthetic weather and pump logs. It includes demo scenarios for overpumping, a water deficit, high energy use, and missing recent logs. Run it again safely to refresh the demo records. To choose the last generated day:

    python scripts/generate_dummy_data.py --end-date 2026-10-15

The command only replaces pump logs for its demo pumps inside the generated 90-day period. Pumped volume is estimated from run hours multiplied by rated discharge. Schedules are advisory; operators make final decisions.

## One-command demo

After completing the Windows setup below, run the PowerShell demo launcher from the repository root:

    .\demo.ps1

It migrates the local database, seeds synthetic demo and copilot guidance data, fetches weather with the configured offline fallback, generates seven-day schedules, runs the water audit, prompts for a superuser if needed, and starts Django and Vite in separate windows. The launcher only operates on this checkout's local `db.sqlite3`; it refuses a configured PostgreSQL database. To explicitly reset the local demo database, run `demo.ps1 -ResetDatabase` and type `RESET` when prompted. Use `demo.ps1 -NoServers` to prepare data without opening server windows.

See [the five-minute walkthrough](docs/demo-walkthrough.md) for the live demo sequence, architecture diagram, and limitations.

## Architecture

```mermaid
flowchart LR
    Browser[React dashboard] -->|/api| Django[Django REST API]
    Browser -->|map tiles| OSM[OpenStreetMap]
    Django --> DB[(SQLite or PostgreSQL)]
    Django --> Scheduler[PuLP scheduler]
    Weather[Open-Meteo and NASA POWER] --> Django
    Copilot[Read-only Copilot tools] --> Django
```

### Screenshots

Capture screenshots from the seeded dashboard before the final presentation. Suggested views: Overview, scheme water balance, generated schedule, open alerts, and Copilot. Save them under `docs/screenshots/` and add them here; keep credentials and personal information out of captures.

## Weather ingestion

Fetch seven days of weather for all schemes (or pass `--scheme-id` to select one):

    python manage.py fetch_weather

Historical daily weather comes from NASA POWER, with reference ET0 from Open-Meteo's archive endpoint. If POWER has not published a recent daily value yet, the command uses Open-Meteo's historical archive. Current and forecast days come from Open-Meteo. Responses are cached and transient failures are retried. If providers are unavailable, the command uses the bundled synthetic sample data unless `--no-fallback` is supplied. Configure timeout, retries, cache lifetime, and fallback behavior with the `WEATHER_API_*` and `USE_CACHED_WEATHER_FALLBACK` variables in `.env`.

Data sources: [Open-Meteo forecast and historical APIs](https://open-meteo.com/en/docs) and [NASA POWER Daily API](https://power.larc.nasa.gov/docs/services/api/temporal/daily/).

For a date range or a specific provider:

    python manage.py fetch_weather --start-date 2026-06-01 --end-date 2026-06-07
    python manage.py fetch_weather --start-date 2026-05-01 --end-date 2026-05-07 --provider nasa-power

NDVI is optional and currently has a no-network `SentinelNDVIStub` interface. Weather ingestion does not depend on satellite data.

## Pump schedule generation

Generate a seven-day cost-aware schedule for all schemes, or select one scheme:

    python manage.py generate_schedules
    python manage.py generate_schedules --scheme-id 1 --days 7

The PuLP optimizer uses active crop seasons, forecast weather, pump discharge and power ratings, configured operating hours, and the applicable tariff. It limits each pump's daily run time and skips runs when forecast rain meets the configured heavy-rain threshold. When installed pump capacity cannot fully meet crop demand, it schedules the maximum available volume and reports the unmet amount. The command stores proposed `Schedule` rows and reports estimated cost and savings against a fixed peak-first baseline that ignores rainfall.

Schedule API routes:

- `GET /api/schemes/{id}/schedule/?from=YYYY-MM-DD&to=YYYY-MM-DD`
- `POST /api/schemes/{id}/schedule/generate/` with `{"start_date":"YYYY-MM-DD","days":7}`

Schedule generation requires an authenticated official or administrator. Its response includes optimized cost, baseline cost, percent savings, and unmet water volume. Configure the operating window, per-pump daily run limit, and heavy-rain threshold with `SCHEDULER_*` variables in `.env`. Scheduling is advisory; the API does not send instructions to operators.

## Water audit

Calculate balances and evaluate alerts for the previous seven days:

    python manage.py run_audit
    python manage.py run_audit --scheme-id 1 --start-date 2026-06-01 --end-date 2026-06-07

The audit estimates pumped volume from pump-log run hours and rated discharge, then compares it with crop demand and effective rain. It checks for possible leakage or overdraw, repeated tail-end deficits, missing logs, and pump energy per run-hour outside configured rated-power bounds. Open alerts are refreshed on repeat runs instead of duplicated. Thresholds are set with `AUDIT_*` variables in `.env`.

Pump anomalies use explicit rated-power sanity checks in this MVP. A statistical IsolationForest detector is deferred until enough per-pump history is available to train it reliably.

## API and roles

Create the default API role groups once, then add users through Django admin:

    python manage.py setup_roles

Use the `official` group for schedule generation, balance and alert views, alert resolution, and dashboard summary access. Add an `operator` user to the `operator` group and create an OperatorAssignment for each scheme they may report on. Operators can view and submit pump logs only for their assigned schemes; staff and superusers have administrator access.

Available data routes include `GET /api/districts/`, `GET /api/schemes/`, `GET /api/schemes/{id}/`, `GET /api/schemes/{id}/water-balance/?period=week`, `GET /api/alerts/?district=&severity=&resolved=`, `POST /api/alerts/{id}/resolve/`, `POST /api/pump-logs/`, and `GET /api/dashboard/summary/`.

The browser dashboard signs in through a CSRF-protected Django session. Create an account with `python manage.py createsuperuser` or Django admin, then use `python manage.py setup_roles` and assign the `official` or `admin` group to grant dashboard audit and schedule permissions.

## Operator messaging

The default `MESSAGING_BACKEND=console` keeps outbound messages in the database outbox and never contacts a phone provider. Each scheme can have an operator phone number and preferred language configured in Django admin. Generate the next day's schedules, then preview the messages without creating them:

    python manage.py send_daily_schedules --dry-run

Queue those messages in the outbox, or send them for a specific day:

    python manage.py send_daily_schedules
    python manage.py send_daily_schedules --date 2026-12-04

`POST /api/messaging/inbound/` accepts the `LOG P1 6.5 42 3.2` format and records the inbound message and pump log. Public webhook requests must pass Twilio signature verification; set `MESSAGING_WEBHOOK_URL` to the exact external HTTPS callback URL when running behind a proxy. `MESSAGING_BACKEND=twilio` enables outbound Twilio SMS/WhatsApp using `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM`. Twilio remains off by default.

Officials and admins can use the **Operator demo** page in the dashboard to submit a simulated SMS or WhatsApp log without contacting an external service. The simulator shows the saved pump log, generated confirmation, and recent outbox history. The API route is `POST /api/messaging/simulate/`; recent message records are available through `GET /api/messaging/outbox/`.

## Operations copilot

The **Copilot** page is available to signed-in officials and administrators. It can answer questions from saved water audits, estimated losses, open alerts, proposed schedules, optimizer comparisons, and operational reference notes. Choose Auto, English, or Odia for replies. Its data tools are read-only and query the application's ORM; the language model does not receive database credentials or SQL access. Chat is available at `POST /api/copilot/chat/`, and scope-based Markdown reports are available at `POST /api/copilot/report/`.

The default provider is Anthropic. Add an API key to your private `.env` file to enable model-backed answers:

    LLM_PROVIDER=anthropic
    ANTHROPIC_API_KEY=your-key
    ANTHROPIC_MODEL=claude-sonnet-5

Without a key, Copilot remains available in offline mode for supported lookups using the same read-only tools. Load the starter operational reference notes with:

    python manage.py seed_knowledge_docs

The command only creates missing notes, so edits to existing knowledge documents are preserved. Answers and reports are advisory: possible losses and water balances are estimates from saved pump logs, not confirmed meter readings or proof of a leak.

## Frontend dashboard

The React/Vite dashboard in `frontend/` reads live districts, schemes, audit summaries, alerts, schedules, and water balances from Django. Official sign-in enables the protected audit and schedule actions. OpenStreetMap tiles require an internet connection.

Keep Django running in one terminal, then start the frontend in another:

    python manage.py runserver

    cd frontend
    npm install
    npm run dev

Vite proxies `/api` requests to `http://127.0.0.1:8000` during local development. Open the URL printed by Vite (usually `http://localhost:5173`).

