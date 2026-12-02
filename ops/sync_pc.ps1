# sync.ps1 : 회사 목록 가져오기 + 면접 후기 업로드 + 요약 업로드 (PowerShell 5.1)
# 저장 위치: $HOME\company_research\sync.ps1 (인코딩 UTF-8 with BOM)
$ErrorActionPreference = "Stop"
$dir = Join-Path $HOME "company_research"
New-Item -ItemType Directory -Force $dir | Out-Null
$log = Join-Path $dir "run_log.txt"
$base = "https://129.225.169.60.sslip.io"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Log($msg) {
  $line = "[" + (Get-Date).ToString("yyyy-MM-dd HH:mm") + "] " + $msg
  Add-Content -Path $log -Value $line -Encoding UTF8
  Write-Output $line
}
function ReadJson($path) {
  $text = [System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8)
  return $text | ConvertFrom-Json
}
function PostJson($url, $token, $obj) {
  $bytes = [System.Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 20))
  $r = Invoke-WebRequest -Uri $url -Method Post -Headers @{ "X-Import-Token" = $token } -ContentType "application/json; charset=utf-8" -Body $bytes -UseBasicParsing
  return $r.StatusCode
}
function Status($err) {
  try { return [int]$err.Exception.Response.StatusCode.value__ } catch { return "연결 오류" }
}
function SourceCode($name) {
  $map = @{ "사람인" = "saramin"; "잡플래닛" = "jobplanet"; "캐치" = "catch"; "잡코리아" = "jobkorea" }
  if ($map.ContainsKey([string]$name)) { return $map[[string]$name] } else { return [string]$name }
}

Log "동기화 시작"

# 1) 회사 목록 (내보내기 API)
try {
  $since = (Get-Date).AddDays(-30).ToString("yyyy-MM-dd")
  $r = Invoke-WebRequest -Uri "$base/api/export/companies?since=$since" -Headers @{ "X-Export-Token" = $env:EXPORT_TOKEN } -UseBasicParsing
  $resp = [System.Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json
  $names = @($resp.회사 | ForEach-Object { $_.회사 })
  [System.IO.File]::WriteAllText((Join-Path $dir "companies.json"), ($names | ConvertTo-Json), $utf8)
  Log ("회사 목록 " + $names.Count + "곳 저장")
} catch {
  Log ("회사 목록 실패: HTTP " + (Status $_))
}

# 2) 면접 후기 업로드 (파일마다, 100건씩)
foreach ($f in Get-ChildItem $dir -Filter "*_interviews.json") {
  try {
    $data = ReadJson $f.FullName
    $items = @($data.items)
    $sent = 0
    for ($i = 0; $i -lt $items.Count; $i += 100) {
      $chunk = $items[$i..([Math]::Min($i + 99, $items.Count - 1))]
      $obj = @{ source = (SourceCode $data.source); collected_at_kst = $data.collected_at_kst; items = $chunk }
      $code = PostJson "$base/api/import/interviews" $env:IMPORT_TOKEN $obj
      $sent += $chunk.Count
    }
    Log ($f.Name + " 업로드 " + $sent + "건 (HTTP " + $code + ")")
  } catch {
    Log ($f.Name + " 업로드 실패: HTTP " + (Status $_))
  }
}

# 3) 요약 업로드 (summary_*.json: 회사별 배열 [{company, rows}])
foreach ($f in Get-ChildItem $dir -Filter "summary_*.json") {
  try {
    $list = @(ReadJson $f.FullName)
    foreach ($s in $list) {
      $code = PostJson "$base/api/import/review-summary" $env:IMPORT_TOKEN @{ company = $s.company; rows = $s.rows }
      Log ($f.Name + " / " + $s.company + " 요약 업로드 (HTTP " + $code + ")")
    }
  } catch {
    Log ($f.Name + " 요약 업로드 실패: HTTP " + (Status $_))
  }
}

Log "동기화 끝"
