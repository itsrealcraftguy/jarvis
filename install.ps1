# =====================================================================================
#  Jarvis-Installer fuer Windows 10/11
#  Aufruf (PowerShell als Administrator):
#    irm https://raw.githubusercontent.com/itsrealcraftguy/jarvis/main/install.ps1 | iex
#  Jarvis braucht Linux. Unter Windows laeuft er in WSL2 (Debian). Er ist dann nur
#  erreichbar, solange der PC an ist. Besser: ein kleiner Server (Raspberry Pi 5, Mini-PC).
# =====================================================================================
$ErrorActionPreference = "Stop"
$Branch = if ($env:JARVIS_BRANCH) { $env:JARVIS_BRANCH } else { "main" }
$Raw = "https://raw.githubusercontent.com/itsrealcraftguy/jarvis/$Branch/install.sh"

function Say($t)  { Write-Host "▸ $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "✓ $t" -ForegroundColor Green }
function Warn($t) { Write-Host "! $t" -ForegroundColor Yellow }

Write-Host "`n  JARVIS Installer (Windows)`n" -ForegroundColor White

# Admin?
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Warn "Bitte PowerShell als Administrator starten (Rechtsklick → Als Administrator ausführen)."; exit 1 }

Write-Host "Wo soll Jarvis laufen?"
Write-Host "  1) Ich habe einen Server (Linux, Raspberry Pi, Proxmox) → dort den Linux-Befehl ausführen"
Write-Host "  2) Kein Server → auf diesem Windows-PC (WSL2)"
$c = Read-Host "Auswahl [2]"
if ($c -eq "1") {
  Write-Host "`nFühre auf deinem Server (per SSH) aus:" -ForegroundColor White
  Write-Host "  curl -fsSL $Raw | bash`n" -ForegroundColor Cyan
  exit 0
}

Warn "Ohne Server läuft Jarvis nur, solange dieser PC an ist."
Warn "Ist der PC aus, kann Jarvis nicht reden: Handy-App, WhatsApp, Telefon und Erinnerungen gehen dann nicht."
$y = Read-Host "Trotzdem auf diesem PC installieren? (j/n) [j]"
if ($y -match "^[nN]") { exit 0 }

# 1) WSL + Debian
$distros = (wsl.exe -l -q 2>$null) -replace "`0", "" | Where-Object { $_ -ne "" }
if (-not ($distros -match "^Debian")) {
  Say "Installiere WSL2 mit Debian (einmalig, danach evtl. Neustart nötig) …"
  wsl.exe --install -d Debian --no-launch
  Warn "Falls Windows einen Neustart verlangt: neu starten und diesen Befehl noch einmal ausführen."
  Say "Lege beim ersten Start von Debian einen Benutzer an …"
  Start-Process -Wait wsl.exe -ArgumentList "-d", "Debian", "--", "true"
}
Ok "WSL/Debian bereit"

# 2) Netzwerk: WSL im Heimnetz erreichbar machen (gespiegeltes Netzwerk) + systemd
$wslcfg = Join-Path $env:USERPROFILE ".wslconfig"
$cfg = if (Test-Path $wslcfg) { Get-Content $wslcfg -Raw } else { "" }
if ($cfg -notmatch "networkingMode\s*=\s*mirrored") {
  if ($cfg -notmatch "\[wsl2\]") { $cfg += "`n[wsl2]`n" }
  $cfg = $cfg -replace "\[wsl2\]", "[wsl2]`nnetworkingMode=mirrored`nvmIdleTimeout=-1"
  Set-Content -Path $wslcfg -Value $cfg -Encoding ascii
  Ok "WSL-Netzwerk gespiegelt (Jarvis unter der IP dieses PCs erreichbar)"
}
wsl.exe -d Debian -u root -- bash -c "grep -q 'systemd=true' /etc/wsl.conf 2>/dev/null || printf '[boot]\nsystemd=true\n' >> /etc/wsl.conf"
wsl.exe --shutdown; Start-Sleep 3

# 3) Firewall fuer Kontrollzentrum (8080) und Handy-App (8443), nur privates Netz
foreach ($p in 8080, 8443) {
  if (-not (Get-NetFirewallRule -DisplayName "Jarvis $p" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName "Jarvis $p" -Direction Inbound -Protocol TCP -LocalPort $p -Action Allow -Profile Private | Out-Null
  }
}
Ok "Firewall: Ports 8080/8443 im privaten Netz offen"

# 4) Linux-Installer in Debian starten
Say "Starte den Jarvis-Installer in Debian …"
wsl.exe -d Debian -u root -- bash -c "apt-get update -qq && apt-get install -y -qq curl ca-certificates >/dev/null && curl -fsSL '$Raw' | JARVIS_MODE=pc bash"

# 5) Beim Anmelden automatisch starten (WSL laeuft sonst nicht im Hintergrund)
$act = New-ScheduledTaskAction -Execute "wsl.exe" -Argument "-d Debian -- sleep infinity"
$trg = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName "Jarvis (WSL)" -Action $act -Trigger $trg -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0) -Force | Out-Null
Ok "Jarvis startet automatisch, wenn du dich bei Windows anmeldest."
Write-Host "`nHinweis: Die PC-Steuerung (Programme, Fenster, Sprechtaste) gibt es bisher nur für Linux/KDE." -ForegroundColor Yellow
