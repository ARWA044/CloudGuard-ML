# One entry point for CloudGuard ML on Windows PowerShell.
[CmdletBinding()]
param(
  [ValidateSet('smoke','collect','existing')][string]$Mode='smoke',
  [string]$RunId='team-smoke',
  [int]$Windows=0,
  [ValidateRange(1,5)][int]$PeoplePerWindow=3,
  [string]$ExistingRun='',
  [switch]$SkipWazuhConfig,
  [switch]$SkipFixtures
)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$script=Join-Path $root 'data-pipeline\scripts\cloudguard_pipeline.py'
$cmd=@($script,'--mode',$Mode,'--run-id',$RunId)
if($Windows -gt 0){$cmd+=@('--windows',[string]$Windows)}
$cmd+=@('--people-per-window',[string]$PeoplePerWindow)
if($ExistingRun){$cmd+=@('--existing-run',$ExistingRun)}
if($SkipWazuhConfig){$cmd+='--skip-wazuh-config'}
if($SkipFixtures){$cmd+='--skip-fixtures'}
& python @cmd
if($LASTEXITCODE -ne 0){throw "CloudGuard pipeline exited with code $LASTEXITCODE"}
