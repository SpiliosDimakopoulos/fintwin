# Daily FinTwin -> master report (scheduled task "FinTwin-master-report", 08:30). Runs from a C: ops checkout that
# follows origin/main once the fix is merged; logs to C:/Users/USER/AppData/Local/fintwin-ops.log. Ends by itself.
$ops = "C:/Users/USER/AppData/Local/fintwin-ops"
$log = "C:/Users/USER/AppData/Local/fintwin-ops.log"
git -C $ops fetch -q origin
git -C $ops cat-file -e origin/main:engine/scripts/master_report.py
if ($LASTEXITCODE -eq 0) { git -C $ops checkout -q --detach origin/main }
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # python prints UTF-8 Greek; PowerShell 5.1 must decode it as such
Set-Location "$ops/engine"
"--- $(Get-Date -Format s)" | Out-File -Append -Encoding utf8 $log
& "C:/Users/USER/.local/bin/uv.exe" run -q python scripts/master_report.py --run "C:/Users/USER/claude_shared/idea_runs/20261208-063432-comp-project" | Out-File -Append -Encoding utf8 $log
