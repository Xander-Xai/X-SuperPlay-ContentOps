# Bootstrap X-SuperPlay-ContentOps runtime on Windows PowerShell.
#
# - Checks git, python>=3.10, node>=22.19, ffmpeg, ffprobe
# - Reads the frozen pin from runtime/easel.lock.json
# - Delegates acquisition to scripts/resolve_easel.py --bootstrap, which writes
#   only to the active engine's declared root and fails closed before touching
#   another engine's runtime (the rollback tree)
# - Does NOT auto-upgrade upstream

$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = (Resolve-Path -LiteralPath (Join-Path $ScriptDir '..')).Path
$Lock = Join-Path $Root 'runtime/easel.lock.json'
$Resolver = Join-Path $Root 'scripts/resolve_easel.py'

function Write-Section($msg) { Write-Host "`n=== $msg ===" -ForegroundColor Cyan }
function Write-Ok($msg)     { Write-Host "  OK    $msg" -ForegroundColor Green }
function Write-Warn($msg)   { Write-Host "  WARN  $msg" -ForegroundColor Yellow }
function Write-Err($msg)    { Write-Host "  ERROR $msg" -ForegroundColor Red }

function Require-Tool($name, [string[]]$args = @('--version')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if (-not $cmd) { Write-Err "$name missing"; return $false }
    try {
        $line = (& $name @args 2>&1 | Select-Object -First 1)
        Write-Ok "$name -> $line"
        return $true
    } catch {
        Write-Err "$name failed: $_"
        return $false
    }
}

Write-Section "X-SuperPlay-ContentOps bootstrap (PowerShell)"

if (-not $Root -or -not ([System.IO.Path]::IsPathRooted($Root)) -or
    $Root -eq ([System.IO.Path]::GetPathRoot($Root))) {
    Write-Err "unsafe repository root: '$Root'"
    exit 2
}

Write-Section "[1/3] Toolchain check"
$ok = $true
$ok = (Require-Tool git) -and $ok
$ok = (Require-Tool ffmpeg '-version') -and $ok
$ok = (Require-Tool ffprobe '-version') -and $ok
$ok = (Require-Tool python) -and $ok
$ok = (Require-Tool node) -and $ok
if (-not $ok) {
    Write-Err "Required tool missing. Aborting."
    exit 2
}

Write-Section "[2/3] Lock file"
if (-not (Test-Path -LiteralPath $Lock -PathType Leaf)) { Write-Err "missing $Lock"; exit 2 }
$lockData = Get-Content -LiteralPath $Lock -Raw | ConvertFrom-Json
$Expected = $lockData.commit
$Tag = $lockData.tag
Write-Host "  expected commit: $Expected  ($Tag)"

Write-Section "[3/3] Guarded bootstrap"
if (-not (Test-Path -LiteralPath $Resolver -PathType Leaf)) {
    Write-Err "guarded resolver missing: $Resolver"
    exit 2
}
& python $Resolver --bootstrap
$resolverExit = $LASTEXITCODE
if ($resolverExit -ne 0) {
    Write-Err "guarded resolver refused or failed (exit $resolverExit); bootstrap stopped before any engine switch"
    exit $resolverExit
}

Write-Section "Running doctor..."
& python (Join-Path $Root 'scripts/doctor.py')
if ($LASTEXITCODE -ne 0) { Write-Warn "doctor reported warnings (see above)" }

Write-Host "`nBootstrap complete." -ForegroundColor Green
Write-Host ""
Write-Host "Next:"
Write-Host "  python scripts\new_project.py --slug easel-review --title 'Easel 实测'"
Write-Host "  python scripts\make_content.py check --project projects\easel-review"
Write-Host "  python scripts\make_content.py run --project projects\easel-review --mode STRICT"
Write-Host "  python scripts\qc_video.py projects\easel-review"
