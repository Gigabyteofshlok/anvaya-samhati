$ErrorActionPreference = 'Stop'
$ProjectRoot = $PSScriptRoot
$Python = 'C:\Users\shlok\.conda\envs\blindspot\python.exe'
$PostgresBin = 'C:\Users\shlok\.conda\envs\blindspot\Library\bin'

function Test-Listener([int]$Port) {
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Wait-Ready([string]$ServiceName, [scriptblock]$Probe) {
    $deadline = (Get-Date).AddSeconds(30)
    do {
        if (& $Probe) {
            Write-Host "$ServiceName is ready." -ForegroundColor Green
            return
        }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "$ServiceName did not become ready. Check its startup logs and port."
}

function Test-ApiHealth([string]$Url) {
    try {
        $health = Invoke-RestMethod -Uri $Url -TimeoutSec 2
        return $health.system -like 'ANVAYA *' -and $health.database -like 'healthy*'
    } catch {
        return $false
    }
}

Write-Host 'Starting ANVAYA SAMHATI...'
if (-not (Test-Listener 5432)) {
    $dataDirectory = Join-Path $ProjectRoot 'database\pgdata'
    $pgVersion = Join-Path $dataDirectory 'PG_VERSION'
    if (-not (Test-Path -LiteralPath $pgVersion)) {
        throw "Existing PostgreSQL data directory is unavailable: $dataDirectory"
    }
    Start-Process -FilePath (Join-Path $PostgresBin 'postgres.exe') -ArgumentList @('-D', ('"{0}"' -f $dataDirectory), '-p', '5432') -WindowStyle Hidden
}
Wait-Ready 'PostgreSQL' {
    & (Join-Path $PostgresBin 'pg_isready.exe') -h 127.0.0.1 -p 5432 -d anvaya_db -q
    $LASTEXITCODE -eq 0
}

if (-not (Test-Listener 8000)) {
    Start-Process -FilePath $Python -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory (Join-Path $ProjectRoot 'backend') -WindowStyle Hidden
}
Wait-Ready 'FastAPI' { Test-ApiHealth 'http://127.0.0.1:8000/api/health' }

if (-not (Test-Listener 5173)) {
    $npm = (Get-Command npm.cmd).Source
    Start-Process -FilePath $npm -ArgumentList @('run', 'dev', '--', '--port', '5173', '--strictPort') -WorkingDirectory (Join-Path $ProjectRoot 'frontend') -WindowStyle Hidden
}
Wait-Ready 'Vite API proxy' { Test-ApiHealth 'http://localhost:5173/api/health' }

Write-Host 'Frontend  http://localhost:5173'
Write-Host 'API docs  http://127.0.0.1:8000/docs'
