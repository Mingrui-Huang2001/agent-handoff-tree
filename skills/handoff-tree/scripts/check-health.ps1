param(
  [string]$Root = (Get-Location).Path
)

$ErrorActionPreference = 'Continue'
Write-Host "=== Handoff Tree Health Check: $Root ===" -ForegroundColor Cyan

# 1. Check .sync-bus.md
$bus = Join-Path $Root ".sync-bus.md"
if (Test-Path $bus) {
  $lines = Get-Content $bus -Encoding UTF8
  $pending = @($lines | Where-Object { $_ -match '^\s*-\s*\[pending\]' })
  Write-Host "[Inbox] Active [pending] entries: $($pending.Count) (Total lines: $($lines.Count))"
  if ($lines.Count -gt 50) {
    Write-Host "  [WARN] .sync-bus.md exceeds 50 lines; archive completed entries to .sync-bus-archive.md." -ForegroundColor Yellow
  }
} else {
  Write-Host "[Inbox] No .sync-bus.md found at $Root"
}

# 2. Check all .agent-handoff.md files under Root (depth <= 4)
$handoffs = Get-ChildItem -Path $Root -Filter ".agent-handoff.md" -File -Force -Recurse -Depth 4 -ErrorAction SilentlyContinue
Write-Host "[Handoffs] Found $($handoffs.Count) .agent-handoff.md file(s)."
foreach ($h in $handoffs) {
  $lineCount = (Get-Content $h.FullName -Encoding UTF8 | Measure-Object -Line).Lines
  $dirName = $h.Directory.Name
  if ($lineCount -gt 45) {
    Write-Host "  [WARN] $($h.FullName) is $lineCount lines (limit <= 40)." -ForegroundColor Yellow
  }
  if ($dirName -match '^(src|dist|build|release|docs|03_源码|06_使用说明|07_发布包|08_软著申报)$') {
    Write-Host "  [ERROR] Misplaced handoff inside deliverable folder: $($h.FullName)" -ForegroundColor Red
  }
}
