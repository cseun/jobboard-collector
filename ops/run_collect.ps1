# run_collect.ps1 : 대상 회사 → Claude 창에 붙여넣기 → 사람이 Enter → 후기 저장·업로드 + 회사별 요약 업로드 (PowerShell 5.1)
# 저장 위치: $HOME\company_research\run_collect.ps1 (인코딩 UTF-8 with BOM)
param([int]$Count = 10)
$ErrorActionPreference = "Stop"
$dir = Join-Path $HOME "company_research"
New-Item -ItemType Directory -Force $dir | Out-Null
$log = Join-Path $dir "run_log.txt"
$stateFile = Join-Path $dir "state.json"
$base = "https://129.225.169.60.sslip.io"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Log($msg) {
  $line = "[" + (Get-Date).ToString("yyyy-MM-dd HH:mm") + "] " + $msg
  Add-Content -Path $log -Value $line -Encoding UTF8
  Write-Output $line
}
function ReadJson($path) {
  return ([System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8)) | ConvertFrom-Json
}
function WriteJson($path, $obj) {
  [System.IO.File]::WriteAllText($path, ($obj | ConvertTo-Json -Depth 20), $utf8)
}
function Status($err) {
  try { return [int]$err.Exception.Response.StatusCode.value__ } catch { return "연결 오류" }
}
function SourceCode($name) {
  $map = @{ "사람인" = "saramin"; "잡플래닛" = "jobplanet"; "캐치" = "catch"; "잡코리아" = "jobkorea" }
  if ($map.ContainsKey([string]$name)) { return $map[[string]$name] } else { return [string]$name }
}
function KeyOf($it) {
  $q = @($it.질문 | Select-Object -First 3) -join ","
  return ([string]$it.회사 + "|" + [string]$it.작성일 + "|" + [string]$it.'직무·기술' + "|" + $q)
}
function PostJson($url, $token, $obj) {
  $bytes = [System.Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 20))
  $r = Invoke-WebRequest -Uri $url -Method Post -Headers @{ "X-Import-Token" = $token } -ContentType "application/json; charset=utf-8" -Body $bytes -UseBasicParsing
  return $r.StatusCode
}

Log ("실행 시작 (대상 " + $Count + "곳)")

# 0) 처리 기록
$done = @()
if (Test-Path $stateFile) { $done = @((ReadJson $stateFile).done_companies) }

# 1) 대상 회사 고르기 (처리 안 한 회사)
try {
  $since = (Get-Date).AddDays(-30).ToString("yyyy-MM-dd")
  $r = Invoke-WebRequest -Uri "$base/api/export/companies?since=$since" -Headers @{ "X-Export-Token" = $env:EXPORT_TOKEN } -UseBasicParsing
  $resp = [System.Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json
  $targets = @($resp.회사 | ForEach-Object { $_.회사 } | Where-Object { $done -notcontains $_ } | Select-Object -First $Count)
} catch {
  Log ("회사 목록 실패: HTTP " + (Status $_)); exit 1
}
if ($targets.Count -eq 0) { Log "처리할 새 회사가 없습니다."; exit 0 }
Log ("대상: " + ($targets -join ", "))

# 2) 대상 목록을 클립보드에 넣고 Claude 창 열기
Set-Clipboard -Value ($targets -join "`r`n")
$url = "https://claude.ai/new"
try { Start-Process "chrome.exe" $url } catch { Start-Process $url }
Start-Sleep -Seconds 8
$ws = New-Object -ComObject WScript.Shell
if ($ws.AppActivate("Claude")) {
  Start-Sleep -Seconds 1
  $ws.SendKeys("^v")
  Log "Claude 창에 대상 목록을 붙여넣었습니다."
} else {
  Log "Claude 창을 찾지 못했습니다. 클립보드 내용을 직접 붙여넣어 주세요."
}

# 3) 사람 확인 1: Claude 창에서 Enter로 수집 시작
Read-Host "Claude 창에서 Enter를 눌러 수집을 시작하세요. 결과가 나오면 결과 JSON의 복사 버튼을 누르고, 여기서 Enter를 누르세요"

# 4) 복사된 결과 읽기 (원본은 raw 파일로 보관)
$raw = Get-Clipboard -Raw
$stamp = (Get-Date).ToString("yyyyMMdd_HHmm")
[System.IO.File]::WriteAllText((Join-Path $dir ("raw_" + $stamp + ".txt")), $raw, $utf8)
$start = $raw.IndexOf("{")
$end = $raw.LastIndexOf("}")
if ($start -lt 0 -or $end -le $start) { Log "결과 JSON을 찾지 못했습니다. raw 파일을 확인하세요."; exit 1 }
$result = $raw.Substring($start, $end - $start + 1) | ConvertFrom-Json

# 5) 후기(items): 사이트별로 나누고 기존 파일에 중복 없이 추가. 직군이 비어 있으면 '직군 미확인'으로 채움
$groups = @{}
$noJob = 0
foreach ($it in @($result.items)) {
  if (-not $it.직군) { $it.직군 = "직군 미확인"; $noJob++ }
  $site = SourceCode $it.사이트
  if (-not $groups.ContainsKey($site)) { $groups[$site] = New-Object System.Collections.ArrayList }
  [void]$groups[$site].Add($it)
}
Log ("직군 빈칸을 '직군 미확인'으로 채움: " + $noJob + "건")

foreach ($site in @($groups.Keys)) {
  $path = Join-Path $dir ($site + "_interviews.json")
  $existing = @()
  if (Test-Path $path) { $existing = @((ReadJson $path).items) }
  $keys = @{}
  foreach ($e in $existing) { $keys[(KeyOf $e)] = 1 }
  $fresh = @()
  foreach ($it in $groups[$site]) {
    $k = KeyOf $it
    if (-not $keys.ContainsKey($k)) { $keys[$k] = 1; $fresh += $it }
  }
  $merged = @($existing) + @($fresh)
  WriteJson $path @{ source = $site; collected_at_kst = (Get-Date).ToString("yyyy-MM-dd"); items = $merged }
  Log ($site + " 저장: 새로 " + $fresh.Count + "건, 합계 " + $merged.Count + "건")
}

# 6) 후기 업로드 (사이트 파일마다, 100건씩)
foreach ($site in @($groups.Keys)) {
  $path = Join-Path $dir ($site + "_interviews.json")
  $data = ReadJson $path
  $items = @($data.items)
  try {
    for ($i = 0; $i -lt $items.Count; $i += 100) {
      $chunk = $items[$i..([Math]::Min($i + 99, $items.Count - 1))]
      $code = PostJson "$base/api/import/interviews" $env:IMPORT_TOKEN @{ source = $site; collected_at_kst = $data.collected_at_kst; items = $chunk }
    }
    Log ($site + " 업로드 완료 (HTTP " + $code + ")")
  } catch {
    Log ($site + " 업로드 실패: HTTP " + (Status $_))
  }
}

# 7) 회사별 요약(summary): 저장 후 업로드
$summaries = @($result.summary)
if ($summaries.Count -gt 0) {
  $sumPath = Join-Path $dir ("summary_" + $stamp + ".json")
  WriteJson $sumPath $summaries
  foreach ($s in $summaries) {
    try {
      $code = PostJson "$base/api/import/review-summary" $env:IMPORT_TOKEN @{ company = $s.company; rows = $s.rows }
      Log ("요약 업로드: " + $s.company + " (HTTP " + $code + ")")
    } catch {
      Log ("요약 업로드 실패: " + $s.company + " HTTP " + (Status $_))
    }
  }
} else {
  Log "요약 결과 없음"
}

# 8) 처리한 회사 기록 (다음 실행에서 제외)
$done = @($done) + @($targets) | Select-Object -Unique
WriteJson $stateFile @{ done_companies = $done }
Log "실행 끝"
