param(
  [string]$Root = (Get-Location).Path
)

$ErrorActionPreference = 'Continue'
Write-Host "=== Handoff Tree Health Check: $Root ===" -ForegroundColor Cyan

# 1. Check .sync-bus.md (strip HTML comments first)
$bus = Join-Path $Root ".sync-bus.md"
if (Test-Path $bus) {
  $raw = Get-Content $bus -Raw -Encoding UTF8
  $clean = [regex]::Replace($raw, '(?s)<!--.*?-->', '')
  $lines = $clean -split '\r?\n'
  $totalLines = (Get-Content $bus -Encoding UTF8).Count
  $pending = @($lines | Where-Object { $_ -match '^\s*-\s*\[pending\]' })
  Write-Host "[Inbox] Active [pending] entries: $($pending.Count) (Total lines: $totalLines)"
  if ($totalLines -gt 50) {
    Write-Host "  [WARN] .sync-bus.md exceeds 50 lines; archive completed entries to .sync-bus-archive.md." -ForegroundColor Yellow
  }

  # Check stuck pending (> 7 days)
  $now = Get-Date
  foreach ($p in $pending) {
    if ($p -match '(\d{4}-\d{2}-\d{2})') {
      try {
        $dt = [datetime]::ParseExact($Matches[1], 'yyyy-MM-dd', $null)
        $age = ($now - $dt).Days
        if ($age -gt 7) {
          Write-Host "  [WARN] Stuck pending ($age days): $($p.Trim())" -ForegroundColor Yellow
        }
      } catch {}
    }
  }

  # Check Ref: / 指针: paths exist under Root (ASCII \u escapes for PS 5.1 compatibility)
  $refMatches = [regex]::Matches($clean, '(?:Ref|\u6307\u9488)\s*[:\uFF1A]\s*`([^`]+)`')
  foreach ($m in $refMatches) {
    $relRef = $m.Groups[1].Value.Trim()
    $fullRef = Join-Path $Root $relRef
    if (-not (Test-Path $fullRef)) {
      Write-Host "  [BROKEN REF] Missing target: $relRef" -ForegroundColor Red
    }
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
  # Check if handoff is older than newest sibling/child file (tolerance 60s)
  $newest = Get-ChildItem -Path $h.Directory.FullName -File -Recurse -Depth 2 -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -ne '.agent-handoff.md' -and $_.FullName -notmatch '\\(\.git|node_modules)\\' } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
  if ($newest -and (($newest.LastWriteTime - $h.LastWriteTime).TotalSeconds -gt 60)) {
    Write-Host "  [STALE] $($h.FullName) older than $($newest.Name) ($($newest.LastWriteTime.ToString('yyyy-MM-dd HH:mm')))" -ForegroundColor Yellow
  }
}


# 3. Read-only Orphan Conversation & Dead IDE Workspace Cache Audit
$cleanPy = Join-Path $PSScriptRoot "clean_orphans.py"
if ((Test-Path -LiteralPath $cleanPy) -and (Get-Command python -ErrorAction SilentlyContinue)) {
  Write-Host ""
  python $cleanPy
}
