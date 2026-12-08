# FinTwin weekly-build fix: the owner's ONE press (see ERRAND_push.md). Ends by itself; writes a marker when done.
# 1 Zenodo webhook off  2 push the fix branch, PR, wait for CI, merge  3 run data once  4 prove the watchdog alerts.
$ErrorActionPreference = "Stop"
$repo = "D:/Projects/products/comp_project"
$gh = "SpiliosDimakopoulos/fintwin"
$br = "idea/20261208-063432-comp-project"
$marker = "C:/Users/USER/AppData/Local/fintwin-ops/errand_push.done"
function Fail($m) { Write-Output "STOP: $m"; exit 1 }

# 1. Zenodo: no DOI for weekly releases (existing records stay). The response holds the hook secret: never printed.
gh api -X PATCH "repos/$gh/hooks/699450046" -F active=false --silent
if ($LASTEXITCODE -ne 0) { Fail "Zenodo webhook PATCH refused" }
$active = gh api "repos/$gh/hooks" --jq '[.[]|select(.active)]|length'
Write-Output "active webhooks: $active"

# 2. The branch must be origin/main + the fix commits only (no rev5 commit may ride along).
git -C $repo fetch -q origin
git -C $repo merge-base --is-ancestor origin/main $br
if ($LASTEXITCODE -ne 0) { Fail "$br is not based on origin/main" }
$mine = @(git -C $repo rev-list $br --not origin/main)
$rev5 = @(git -C $repo rev-list origin/rev5 --not origin/main)
if (@($mine | Where-Object { $rev5 -contains $_ }).Count -gt 0) { Fail "the branch carries rev5 commits" }
Write-Output "fix commits: $($mine.Count)"
git -C $repo push -q origin "${br}:refs/heads/fix/weekly-build"
if ($LASTEXITCODE -ne 0) { Fail "push refused" }
$body = "Weekly data build fails since 2026-11-16: the golden export wrote 12 of the 29 keys the web parity test requires. Fix + contract test, B4 archive verifier and derived gap marker (weeks 2026-47..50 marked, not re-run), watchdog (issue per failure, one re-run, timeout warning, Tuesday freshness and catch-up), daily master report. Web parity and the site build now run in their own job (deploy waits for it); the archive gates only on the aggregate job, so a web break no longer stops the B4 archive."
$url = gh pr create -R $gh --base main --head fix/weekly-build --title "Weekly build fix: all golden keys, B4 gap marker, watchdog" --body $body
Write-Output "PR: $url"
Start-Sleep -Seconds 20
gh pr checks $url -R $gh --watch --fail-fast
if ($LASTEXITCODE -ne 0) { Fail "CI failed on the PR: $url" }
gh pr merge $url -R $gh --merge --delete-branch
if ($LASTEXITCODE -ne 0) { Fail "merge refused: $url" }

# 3. One data run now; when it is green, predictions-archive follows by itself and derives the gap marker
#    (gap_weeks 2026-47..50). If it does not, the Tuesday watchdog dispatches it.
gh workflow run data.yml -R $gh --ref main
# 4. Proof the alert path works: the watchdog opens and closes one test issue (an e-mail reaches the owner).
gh workflow run watchdog.yml -R $gh --ref main -f mode=fixture

New-Item -ItemType File -Force $marker | Out-Null
Write-Output "done: $marker"
