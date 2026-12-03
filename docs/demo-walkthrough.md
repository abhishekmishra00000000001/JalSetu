# JalSetu five-minute demo

The setup below happens before the timed walkthrough. Use a local demo database so seeding, scheduling, auditing, and resolving alerts affect only demo records.

## Before the demo

Install Git, Python 3.11 or newer, and Node.js with npm. Use Node.js 22.12 or newer for the Vite version in this checkout. Open PowerShell in the repository root.

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
}
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

Leave `DATABASE_URL` unset or blank in the demo environment to use local SQLite. Check your existing `.env` and shell environment before running the data setup. Choose your own local username and password when Django prompts you.

```powershell
python manage.py check
python manage.py migrate
python manage.py seed_demo_data
python manage.py setup_roles
python manage.py createsuperuser
```

The seed command defaults to today and creates three districts, nine schemes, pumps, crop and tariff records, and 90 days of synthetic weather and pump history. Keep the default dates so the audit window overlaps the seeded history.

Fetch the next seven days of weather starting today, generate schedules for the same window, and audit the seven-day period ending today.

```powershell
python manage.py fetch_weather
python manage.py generate_schedules
python manage.py run_audit
```

The weather command uses Open-Meteo for current and forecast dates and can fall back to the bundled sample when the provider is unavailable. Check the command output for fallback use. The schedule command reports saved runs, estimated cost, baseline cost, savings, and unmet demand. The audit saves balances and creates or refreshes open alerts.

### Start two PowerShell terminals

**Terminal 1** stays in the repository root and runs Django.

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py runserver 127.0.0.1:8000
```

Open Django admin at <http://127.0.0.1:8000/admin/> and sign in with the superuser. The superuser can also run the entire dashboard demo. To show the official role separately, create a user under **Users**, then edit that user and add the **official** group. An **operator** user needs an **Operator assignment** for each scheme they may report on. The **admin** group grants administrator access to the API, and Django admin itself requires staff access and the applicable permissions.

**Terminal 2** starts in the repository root and runs the React frontend.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
npm.cmd run dev -- --port 5173 --strictPort
```

Open <http://localhost:5173/>. Vite forwards `/api` to Django on port 8000. Keep both terminals running.

## Live walkthrough

| Time | Show |
| --- | --- |
| 0:00–1:00 | Open **Overview** and use **Official sign in** with the superuser or an official account. Change the district filter and show how the scheme map and performance table narrow. Click a map marker to show its scheme and latest audit efficiency when available. |
| 1:00–2:00 | Open **Schemes**, search for a scheme, and select **Water balance** on its row. Compare pumped volume, crop need, estimated delivery, and deficit. |
| 2:00–3:15 | Open **Schedules**, select a scheme, and use today's start date and **7 days** to view the saved plan. Show a pump's run time, planned volume, and estimated cost. Select **Generate schedule** to show the new plan's cost, savings, and unmet demand. If the plan has no runs, try another scheme or explain the result from the forecast and demand. |
| 3:15–5:00 | Open **Alerts** and choose **Open alerts**. If the selected district has none, switch the district filter back to all districts. Read an alert and its suggested action, then click **Resolve** on a demo alert. Switch to **Resolved alerts** to verify it moved. |

## Architecture of the demo flow

```mermaid
flowchart LR
    Browser["React dashboard with Leaflet"] -->|"/api requests"| Vite["Vite development proxy"]
    Vite --> API["Django REST API with session auth and role checks"]
    Browser -->|Map tiles| OSM["OpenStreetMap"]
    Admin["Django admin"] --> DB[("Django database: SQLite or PostgreSQL")]
    API --> DB
    API -->|Generate schedule| Scheduler["PuLP scheduler"]
    Seed["seed_demo_data"] --> DB
    Weather["fetch_weather"] -->|Requests daily weather| Providers["Open-Meteo and NASA POWER"]
    Weather -->|Saves weather| DB
    ScheduleCmd["generate_schedules"] --> Scheduler
    Scheduler -->|Reads inputs and saves schedule runs| DB
    Audit["run_audit"] -->|Reads inputs and saves balances and alerts| DB
```

## Limitations

- The demo dataset is synthetic. Weather fetched from external providers can replace seeded values for the requested dates, and the bundled weather fallback is synthetic.
- Pumped water is estimated from logged run-hours multiplied by each pump's rated discharge.
- Schedules are advisory. Operators make the final decision about when to run pumps.
- OpenStreetMap tiles require internet access. The scheme table remains available from the local Django API.
