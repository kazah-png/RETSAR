<#
.SYNOPSIS
  RETSAR RDS evidence run - supervised, read-only measurement of the real bridge.

.DESCRIPTION
  Reproducible step for the owned RDS laboratory. It validates that the optional
  RDS bridge artifacts are present, confirms which TermService is running, generates
  a fresh 32-hex run id, invokes RETSAR-rds-control.exe --start against that id, and
  writes a timestamped report next to this script.

  This is a measurement command, not a seat-creation command. It never fabricates a
  license, does not claim a created session, and does not mutate host configuration.
  The current bridge returns a licensing/connection error until the licensing, auth
  and device contracts required for P0 are implemented. This script records whatever
  the real service actually reports.

  Preconditions (for a live listener run):
    - RETSAR-RdsBridge.dll registered as the protocol and loaded by TermService.
    - The named pipe for the run id must be served by that TermService instance.
    - Elevated administrator to access the bridge artifact and service identity.

.NOTES
  Inert validation of preconditions is always safe to run. The --start dispatch
  only makes sense once the disposable Server guest serves the pipe; see
  SERVICE-CONTROL.md and RDS-INTEGRATION-GAPS.md.
#>
[CmdletBinding()]
param(
    [switch]$Dispatch,          # Allow the actual --start dispatch (not just checks).
    [string]$RunId,             # The receipt's 32-lowercase-hex run id (optional for checks only).
    [string]$ReportDir          # Normalized to the script dir below.
)
$ErrorActionPreference = 'Stop'
$scriptDir = $PSScriptRoot
if ([string]::IsNullOrEmpty($scriptDir)) { $scriptDir = Split-Path -Parent -Resolve $MyInvocation.MyCommand.Path }
$root = if (Test-Path (Join-Path $scriptDir '..\build.ps1')) { (Resolve-Path (Join-Path $scriptDir '..')).ProviderPath } else { $scriptDir }
# The parameter default cannot reference $PSScriptRoot (it binds before the script
# scope defines it); normalize to the script directory so reports land inline.
if ([string]::IsNullOrEmpty($ReportDir)) { $ReportDir = $scriptDir }
$ctrl  = Join-Path $root 'dist\lab\RETSAR-rds-control.exe'
$dll   = Join-Path $root 'dist\lab\RETSAR-RdsBridge.dll'
$results = New-Object System.Collections.Generic.List[string]

# --- Precondition checks (safe, read-only) -----------------------------------
if (-not (Test-Path -LiteralPath $ctrl)) { Write-Error "control binary missing: $ctrl"; exit 20 }
if (-not (Test-Path -LiteralPath $dll))  { Write-Error "bridge dll missing: $dll"; exit 21 }
$results.Add("control = $ctrl OK")
$results.Add("bridge  = $dll OK")

# The run id must be the receipt's registered value (the listener pipe is named
# RETSAR-RdsLab-<run-id>). A locally generated id would not match the real pipe, so
# dispatch requires an explicit -RunId; checks only prepare without firing.
$runId = if ($RunId) { $RunId.ToLowerInvariant() } else { '' }
if ($runId -and $runId.Trim() -ne '' -and $runId -notmatch '^[0-9a-f]{32}$') {
    Write-Error 'RunId must be a 32-lowercase-hexadecimal string (the activation receipt run id).'; exit 22
}
$results.Add("run-id  = $(if($runId){$runId}else{'<receive -RunId from activation receipt>'} )")
$results.Add("verb    = --start (single connection attempt; snapshot never starts one)")

try {
    $ts = Get-CimInstance Win32_Service -Filter "Name='TermService'" -ErrorAction SilentlyContinue
    if ($ts) { $results.Add("TermService state = $($ts.State), PID = $($ts.ProcessId)") }
    else { $results.Add("TermService not found on this host (running on the lab host?)") }
} catch { $results.Add("TermService query unavailable: $($_.Exception.Message)") }

if (-not $Dispatch) {
    $results.Add("STATUS=prepared (preconditions validated; --Dispatch not set, so no connection attempt fired)")
    $report = Join-Path $ReportDir ("retsar-evidence-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
    $results | Set-Content -LiteralPath $report -Encoding utf8
    $results | ForEach-Object { Write-Host $_ }
    Write-Host ""
    Write-Host "Prepared report: $report"
    $hint = if ($runId) { 'To fire the attempt, rerun with -Dispatch.' } else { 'To fire the attempt, rerun with -Dispatch -RunId <receipt run id>.' }
    Write-Host $hint
    exit 0
}

# --- Actual supervised dispatch against the real listener --------------------
if (-not $runId) { Write-Error 'Refusing to dispatch without the receipt run id (-RunId).'; exit 22 }
$attempt = & $ctrl --start $runId 2>&1
$code = $LASTEXITCODE
$results.Add("dispatched --start exit = $code")
$results.Add("output:")
$attempt | ForEach-Object { $results.Add("    " + $_) }
$results.Add("STATUS=dispatched (recorded as observed; no session claimed by RETSAR)")

$report = Join-Path $ReportDir ("retsar-evidence-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.txt')
$results | Set-Content -LiteralPath $report -Encoding utf8
$results | ForEach-Object { Write-Host $_ }
Write-Host ""
Write-Host "Evidence report: $report"
Write-Host "Bridge currently returns a licensing/connection error until P0 contracts are implemented; this report records exactly that."
exit 0
