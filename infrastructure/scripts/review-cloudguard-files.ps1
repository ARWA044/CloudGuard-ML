# Read-only repository hygiene review. Never deletes or uploads files.
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $root
Write-Host '[INFO] Git changes:'
git status --short
Write-Host "`n[INFO] Tracked generated data/credentials (if any):"
$tracked = @(git ls-files)
$danger=@($tracked | Where-Object {$_ -match '(^|/)(\.env|\.iam-credentials\.json|raw_minio_audit\.jsonl|\.venv/|data-pipeline/data/|infrastructure/shared/logs/)'} )
if($danger.Count){$danger | ForEach-Object {Write-Host "  REVIEW: $_"}}
else{Write-Host '  None detected.'}
Write-Host "`n[INFO] Older scripts retained for compatibility:"
@('data-pipeline/scripts/generate_activity.py','data-pipeline/scripts/run_real_activity.py') | ForEach-Object {
  if(Test-Path $_){Write-Host "  LEGACY: $_"}
}
Write-Host "`n[INFO] Local-only generated data directories (do not delete automatically):"
Get-ChildItem 'data-pipeline/data' -Directory -ErrorAction SilentlyContinue | ForEach-Object {Write-Host "  PRIVATE: $($_.Name)"}
Write-Host "`n[INFO] No files were modified or removed. Review before using git rm --cached."
