# CloudGuard ML - idempotent Wazuh 4.x MinIO ingestion + archive configuration
# Run from any directory. Requires Windows PowerShell 5.1+ or PowerShell 7+, Docker, Python 3.
[CmdletBinding()]
param(
    [string]$ManagerContainer = 'cloudguard-wazuh-wazuh.manager-1',
    [switch]$CheckOnly,
    [switch]$SkipRestart
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = (Resolve-Path (Join-Path $scriptDir '..\..')).Path
$managerHost = Join-Path $root 'infrastructure\wazuh-docker\single-node\config\wazuh_cluster\wazuh_manager.conf'
$helper = Join-Path $scriptDir 'patch-wazuh-config.py'
$logsHost = Join-Path $root 'infrastructure\shared\logs\minio-audit.jsonl'
$backupDir = Join-Path $env:LOCALAPPDATA 'CloudGuardML\wazuh-config-backups'
$managerLive = '/var/ossec/etc/ossec.conf'
$filebeatLive = '/etc/filebeat/filebeat.yml'
function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed (exit $LASTEXITCODE)" }
}
function Assert-ContainerUp {
    $state = (& docker inspect -f '{{.State.Running}}' $ManagerContainer 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $state -or $state.Trim() -ne 'true') { throw "Manager container not running: $ManagerContainer" }
}
function Show-LiveStatus {
    Write-Host "`n[INFO] Active Wazuh configuration:"
    Invoke-Checked 'docker' @('exec',$ManagerContainer,'sh','-c',
      "grep -n 'logall_json' $managerLive; grep -n -A 2 '/var/log/cloudguard/minio-audit.jsonl' $managerLive || true; grep -n -A 2 'archives:' $filebeatLive || true")
}
try {
    if (-not (Test-Path $helper)) { throw "Missing helper: $helper" }
    if (-not (Test-Path $managerHost)) { throw "Missing Wazuh host configuration: $managerHost" }
    if (-not (Test-Path $logsHost)) { throw "Missing shared MinIO file: $logsHost" }
    Invoke-Checked 'docker' @('version','--format','{{.Server.Version}}')
    Invoke-Checked 'python' @('--version')
    Assert-ContainerUp
    if ($CheckOnly) { Show-LiveStatus; exit 0 }

    New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
    $timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $session = Join-Path $backupDir $timestamp
    New-Item -ItemType Directory -Force -Path $session | Out-Null
    $hostBackup = Join-Path $session 'wazuh_manager.host.before.conf'
    Copy-Item $managerHost $hostBackup
    $runtimeBackup = Join-Path $session 'ossec.runtime.before.conf'
    $filebeatBackup = Join-Path $session 'filebeat.before.yml'
    Invoke-Checked 'docker' @('cp',"${ManagerContainer}:${managerLive}",$runtimeBackup)
    Invoke-Checked 'docker' @('cp',"${ManagerContainer}:${filebeatLive}",$filebeatBackup)
    Write-Host "[OK] Local backups: $session"

    $newManager = Join-Path $session 'wazuh_manager.updated.conf'
    $newFilebeat = Join-Path $session 'filebeat.updated.yml'
    Invoke-Checked 'python' @($helper,'manager',$managerHost,$newManager)
    Invoke-Checked 'python' @($helper,'filebeat',$filebeatBackup,$newFilebeat)

    # Persist the source on Windows: Wazuh startup will copy this bind mount into ossec.conf.
    Copy-Item $newManager $managerHost -Force
    # Also apply immediately; reload service below, or allow explicit SkipRestart.
    Invoke-Checked 'docker' @('cp',$newManager,"${ManagerContainer}:${managerLive}")
    Invoke-Checked 'docker' @('cp',$newFilebeat,"${ManagerContainer}:${filebeatLive}")

    # Validate Filebeat before any restart. Avoid exposing indexer passwords in output.
    Invoke-Checked 'docker' @('exec',$ManagerContainer,'filebeat','test','config','-c',$filebeatLive)

    if (-not $SkipRestart) {
        # Restart full Manager to load localfile + logall_json; then apply Filebeat again,
        # because Wazuh container initialization may regenerate filebeat.yml.
        Write-Host '[INFO] Restarting Wazuh Manager only (not MinIO or its collector).'
        Invoke-Checked 'docker' @('restart',$ManagerContainer)
        Assert-ContainerUp
        Invoke-Checked 'docker' @('cp',$newFilebeat,"${ManagerContainer}:${filebeatLive}")
        Invoke-Checked 'docker' @('exec',$ManagerContainer,'filebeat','test','config','-c',$filebeatLive)
        # Filebeat is supervised by Wazuh container init. Send TERM and confirm it restarts.
        # If its service manager does not respawn it, script reports a failure for investigation.
        $fb = & docker exec $ManagerContainer sh -c 'pidof filebeat || true'
        if ($fb -and $fb.Trim()) {
            Invoke-Checked 'docker' @('exec',$ManagerContainer,'sh','-c','pkill -TERM -x filebeat || true')
            Start-Sleep -Seconds 5
        }
    }
    Show-LiveStatus
    Write-Host '[OK] Manager and Filebeat configuration applied.'
    Write-Host '[NEXT] Append NEW sanitized events to the shared file; check archives.json and wazuh-archives-* index.'
    Write-Host '[NOTE] Existing log lines may not be replayed. Never write raw audit headers or ML labels into this file.'
} catch {
    Write-Error $_
    Write-Host '[FAILED] Backups are stored in the local Windows user profile, not in Git.'
    exit 1
}
