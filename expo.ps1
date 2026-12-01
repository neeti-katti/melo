# Melo - expo launcher.
# Serves the app to every device on the same Wi-Fi (open the printed address on a phone). Run from the project folder:  .\expo.ps1
# The first time, Windows Firewall asks whether Python may accept connections:
# allow it on PRIVATE networks only.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$port = 8000
$env:HF_HUB_OFFLINE = "1"          # the vibe model is saved in data/models; never look online
Write-Host ""
Write-Host "  melo is starting (takes ~15 s to load the catalogue)..." -ForegroundColor Magenta
Write-Host "  on this laptop : http://localhost:$port"
$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
       Where-Object { $_.IPAddress -match '^(192\.168|10\.|172\.(1[6-9]|2\d|3[01]))' -and
                      $_.IPAddress -notlike '192.168.56.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
       Select-Object -First 1).IPAddress
if ($ip) { Write-Host "  on phones      : http://${ip}:$port  (type this into a phone browser)" }
else     { Write-Host "  no Wi-Fi address found: phones can't join until the laptop is on a network" -ForegroundColor Yellow }
Write-Host ""
Start-Job -ScriptBlock {
  param($p)
  for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-WebRequest -UseBasicParsing "http://localhost:$p/api/artists" -TimeoutSec 2 | Out-Null; Start-Process "http://localhost:$p"; break }
    catch { Start-Sleep -Seconds 2 }
  }
} -ArgumentList $port | Out-Null
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port $port
