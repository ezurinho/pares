param(
    [string]$Exe = $env:PARES_EXE,
    [int]$Port = $(if ($env:PARES_PORT) { [int]$env:PARES_PORT } else { 8094 })
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $PSScriptRoot
if (-not $Exe) { $Exe = Join-Path $here "smoke/app/pares.exe" }
if (-not (Test-Path $Exe)) {
    Write-Host "Smoke check failed: pares.exe is missing at $Exe"
    exit 2
}
$data = if ($env:PARES_CONSOLE_DIR) { $env:PARES_CONSOLE_DIR } else { $here }
New-Item -ItemType Directory -Force $data | Out-Null
$out = Join-Path $data "console-server.out.txt"
$err = Join-Path $data "console-server.err.txt"
$status = Join-Path $data "console-status.txt"
Set-Content -Encoding ascii $status "starting"
$proc = Start-Process -FilePath $Exe -ArgumentList "serve", "--port", $Port `
    -WorkingDirectory (Split-Path -Parent $Exe) -PassThru `
    -RedirectStandardOutput $out -RedirectStandardError $err

try {
    $health = $null
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Milliseconds 500
        try {
            $health = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
            if ($health.status -eq "ok") { break }
        } catch { }
    }
    if ($null -eq $health -or $health.status -ne "ok") {
        throw "health did not report status ok"
    }
    if ($health.mode -ne "paper") {
        throw "health reported mode '$($health.mode)', not paper"
    }
    $page = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/" -TimeoutSec 5
    if ($page.StatusCode -ne 200) { throw "dashboard returned $($page.StatusCode)" }
    if ($page.Content -notmatch "Pares") { throw "dashboard has no Pares marker" }
    if ($page.Content -notmatch "paper") { throw "dashboard has no paper marker" }
    $overview = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$Port/api/overview" -TimeoutSec 5
    if ($overview.StatusCode -ne 200) { throw "overview returned $($overview.StatusCode)" }
    $body = $overview.Content | ConvertFrom-Json
    if (-not $body.series -or $body.series.Count -lt 1) { throw "overview has no series rows" }
    if ($body.series_source -notin @("live", "report", "mixed")) {
        throw "overview source is '$($body.series_source)'"
    }
    $bad = @($body.series | Where-Object { -not $_.symbol -or -not $_.market -or $_.rows -lt 0 })
    if ($bad.Count -gt 0) {
        throw "overview has $($bad.Count) rows without a symbol, market or row count"
    }
    Write-Host ""
    Write-Host ("Smoke check: health ok, mode paper, dashboard 200, series={0} source={1}" -f $body.series.Count, $body.series_source)
    Write-Host ("Paper dashboard: http://127.0.0.1:{0}" -f $Port)
    Set-Content -Encoding ascii $status ("ok series={0} source={1}" -f $body.series.Count, $body.series_source)
} catch {
    $message = $_.Exception.Message
    Set-Content -Encoding ascii $status ("failed: {0}" -f $message)
    Write-Host ("Smoke check failed: {0}" -f $message)
    exit 1
} finally {
    if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
}
