[CmdletBinding()]
param(
    [switch]$ResetDatabase,
    [switch]$NoServers
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path $PSScriptRoot).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$frontendRoot = Join-Path $repoRoot "frontend"
$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source

function Invoke-Django {
    param([Parameter(Mandatory)][string[]]$Arguments)

    & $python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Django command failed (exit code $LASTEXITCODE): python $($Arguments -join ' ')"
    }
}

function Test-PortInUse {
    param([Parameter(Mandatory)][int]$Port)

    return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
}

Set-Location $repoRoot

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "The project virtual environment is missing. Follow the setup steps in docs\demo-walkthrough.md, then run .\demo.ps1 again."
}
if (-not (Test-Path -LiteralPath (Join-Path $repoRoot ".env") -PathType Leaf)) {
    Copy-Item -LiteralPath (Join-Path $repoRoot ".env.example") -Destination (Join-Path $repoRoot ".env")
    Write-Host "Created .env from .env.example. Review its local settings before continuing."
}
if (-not $npm) {
    throw "npm.cmd was not found. Install Node.js 22.12 or newer, reopen PowerShell, and retry."
}
if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot "node_modules") -PathType Container)) {
    Write-Host "Installing frontend dependencies from the committed package lock..."
    Push-Location $frontendRoot
    try {
        & $npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed (exit code $LASTEXITCODE)." }
    }
    finally { Pop-Location }
}

# Read Django's resolved database settings so a populated PostgreSQL database
# or a SQLite file outside this checkout can never be reset or demo-seeded.
$databaseJson = & $python -c "import os,json; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); import django; django.setup(); from django.conf import settings; db=settings.DATABASES['default']; print(json.dumps({'engine':db['ENGINE'],'name':str(db['NAME'])}))"
if ($LASTEXITCODE -ne 0) { throw "Could not inspect Django's configured database." }
$database = $databaseJson | ConvertFrom-Json
$expectedDatabase = [IO.Path]::GetFullPath((Join-Path $repoRoot "db.sqlite3"))
if ($database.engine -ne "django.db.backends.sqlite3" -or [IO.Path]::GetFullPath($database.name) -ne $expectedDatabase) {
    throw "The demo script only runs against this checkout's local db.sqlite3. Current database: $($database.engine) / $($database.name). Clear DATABASE_URL in .env to use the local demo database."
}

if (-not $NoServers) {
    foreach ($port in @(8000, 5173)) {
        if (Test-PortInUse -Port $port) {
            throw "Port $port is already in use. Stop the existing server or free that port before running the demo script."
        }
    }
}

if ($ResetDatabase) {
    Write-Warning "This deletes the local demo database at $expectedDatabase."
    $confirmation = Read-Host "Type RESET to confirm"
    if ($confirmation -cne "RESET") { throw "Database reset cancelled; no demo records were changed." }

    foreach ($path in @($expectedDatabase, "$expectedDatabase-wal", "$expectedDatabase-shm")) {
        if (Test-Path -LiteralPath $path) {
            $resolvedPath = [IO.Path]::GetFullPath($path)
            if (-not $resolvedPath.StartsWith($repoRoot, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Refusing to remove a database file outside the repository: $resolvedPath"
            }
            Remove-Item -LiteralPath $resolvedPath -Force
        }
    }
}

Write-Host "Checking Django configuration..."
Invoke-Django -Arguments @("manage.py", "check")
Invoke-Django -Arguments @("manage.py", "migrate", "--noinput")
Invoke-Django -Arguments @("manage.py", "setup_roles")
Invoke-Django -Arguments @("manage.py", "seed_demo_data")
Invoke-Django -Arguments @("manage.py", "seed_knowledge_docs")
Invoke-Django -Arguments @("manage.py", "fetch_weather")
Invoke-Django -Arguments @("manage.py", "generate_schedules", "--days", "7")
Invoke-Django -Arguments @("manage.py", "run_audit")

$superuserExists = & $python manage.py shell -c "from django.contrib.auth import get_user_model; print('yes' if get_user_model().objects.filter(is_superuser=True).exists() else 'no')"
if ($LASTEXITCODE -ne 0) { throw "Could not check whether a Django superuser exists." }
if (($superuserExists | Select-Object -Last 1).Trim() -ne "yes") {
    Write-Host "Create a local superuser account for signing into the dashboard."
    Invoke-Django -Arguments @("manage.py", "createsuperuser")
}

if ($NoServers) {
    Write-Host "Demo data is ready. Start Django and Vite using the commands in docs\demo-walkthrough.md."
    exit 0
}

$node = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
if (-not $node) { throw "node.exe was not found. Install Node.js 22.12 or newer and retry." }

Write-Host "Starting Django at http://127.0.0.1:8000/ ..."
$djangoProcess = Start-Process -FilePath $python `
    -ArgumentList @("manage.py", "runserver", "127.0.0.1:8000") `
    -WorkingDirectory $repoRoot -PassThru

Write-Host "Starting Vite at http://localhost:5173/ ..."
$viteProcess = Start-Process -FilePath $node `
    -ArgumentList @("node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "5173", "--strictPort") `
    -WorkingDirectory $frontendRoot -PassThru

Write-Host "Demo is starting in separate terminal windows. Sign in with your Django superuser."
Write-Host "Django PID: $($djangoProcess.Id) | Vite PID: $($viteProcess.Id)"
Write-Host "Walkthrough: docs\demo-walkthrough.md"
