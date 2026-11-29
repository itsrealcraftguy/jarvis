#!/usr/bin/env bash
# =====================================================================================
#  Jarvis-Installer (Debian / Ubuntu / Raspberry Pi OS)
#  Aufruf:  curl -fsSL https://raw.githubusercontent.com/itsrealcraftguy/jarvis/main/install.sh | bash
#  Optionen per Umgebung:  JARVIS_MODE=server|pc|proxmox   JARVIS_YES=1 (keine Rueckfragen, Standardwerte)
#                          JARVIS_REPO=<git-url>  JARVIS_BRANCH=main  JARVIS_DIR=/opt/jarvis
# =====================================================================================
set -euo pipefail

REPO="${JARVIS_REPO:-https://github.com/itsrealcraftguy/jarvis.git}"
BRANCH="${JARVIS_BRANCH:-main}"
DIR="${JARVIS_DIR:-/opt/jarvis}"
ETC=/etc/jarvis
DATA=/var/lib/jarvis
PJ_VERSION=2.15.1
RAW="https://raw.githubusercontent.com/itsrealcraftguy/jarvis/${BRANCH}/install.sh"

# ---------- Ausgabe & Eingabe (funktioniert auch bei "curl | bash") ----------
c_b=$'\e[1m'; c_c=$'\e[36m'; c_g=$'\e[32m'; c_y=$'\e[33m'; c_r=$'\e[31m'; c_0=$'\e[0m'
say()  { printf '%s\n' "${c_c}▸${c_0} $*"; }
ok()   { printf '%s\n' "${c_g}✓${c_0} $*"; }
warn() { printf '%s\n' "${c_y}!${c_0} $*"; }
die()  { printf '%s\n' "${c_r}✗ $*${c_0}" >&2; exit 1; }
TTY=/dev/tty; [ -r "$TTY" ] || TTY=/dev/stdin
ask()  { # ask "Frage" "Standard" -> Antwort
  local q="$1" d="${2:-}" a
  if [ "${JARVIS_YES:-0}" = 1 ]; then echo "$d"; return; fi
  read -r -p "  ${c_b}${q}${c_0}${d:+ [$d]}: " a < "$TTY" || true; echo "${a:-$d}"; }
yesno() { # yesno "Frage" j|n -> 0 = ja
  local a; a=$(ask "$1 (j/n)" "${2:-n}"); [[ "$a" =~ ^[jJyY] ]]; }
secret() { # geheime Eingabe ohne Echo
  local q="$1" a
  if [ "${JARVIS_YES:-0}" = 1 ]; then echo ""; return; fi
  read -r -s -p "  ${c_b}${q}${c_0} (leer = später): " a < "$TTY" || true; echo >&2; echo "$a"; }
rand() { head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "${1:-32}"; }

SUDO=""; [ "$(id -u)" -eq 0 ] || SUDO="sudo"
[ -n "$SUDO" ] && ! command -v sudo >/dev/null && die "Bitte als root ausführen oder sudo installieren."
asj() { if [ "$(id -u)" -eq 0 ]; then runuser -u jarvis -- "$@"; else sudo -u jarvis "$@"; fi; }   # als Benutzer jarvis ausfuehren

cat <<'EOF'

     ██╗ █████╗ ██████╗ ██╗   ██╗██╗███████╗
     ██║██╔══██╗██╔══██╗██║   ██║██║██╔════╝
     ██║███████║██████╔╝██║   ██║██║███████╗
██   ██║██╔══██║██╔══██╗╚██╗ ██╔╝██║╚════██║
╚█████╔╝██║  ██║██║  ██║ ╚████╔╝ ██║███████║
 ╚════╝ ╚═╝  ╚═╝╚═╝  ╚═╝  ╚═══╝  ╚═╝╚══════╝   Installer

EOF

# ---------- 1. Wo soll Jarvis laufen? ----------
MODE="${JARVIS_MODE:-}"
if [ -z "$MODE" ]; then
  echo "${c_b}Wo soll Jarvis laufen?${c_0}"
  echo "  1) Auf diesem Gerät als Server: läuft rund um die Uhr (Mini-PC, Raspberry Pi 5, VM, LXC)  ${c_g}empfohlen${c_0}"
  command -v pveversion >/dev/null 2>&1 && echo "  2) Proxmox erkannt: eigenen Container (LXC) für Jarvis anlegen und dort installieren"
  echo "  3) Ich habe keinen Server: auf diesem PC installieren"
  case "$(ask "Auswahl" 1)" in 2) MODE=proxmox;; 3) MODE=pc;; *) MODE=server;; esac
fi

# ---------- 1b. Proxmox: Container anlegen und Installer darin starten ----------
if [ "$MODE" = proxmox ]; then
  command -v pct >/dev/null || die "Proxmox (pct) nicht gefunden."
  [ "$(id -u)" -eq 0 ] || die "Auf dem Proxmox-Host bitte als root ausführen."
  CTID=$(pvesh get /cluster/nextid); STORE=$(ask "Speicher für den Container" "local-lvm")
  RAM=$(ask "Arbeitsspeicher in MB (mind. 3072, mit Spracherkennung 4096+)" 4096); CORES=$(ask "CPU-Kerne" 4); DISK=$(ask "Festplatte in GB" 24)
  say "Lade Debian-13-Vorlage …"; pveam update >/dev/null
  TPL=$(pveam available --section system | awk '/debian-13-standard/ {print $2}' | sort | tail -1)
  [ -n "$TPL" ] || die "Keine Debian-13-Vorlage gefunden."
  pveam list local | grep -q "$TPL" || pveam download local "$TPL"
  say "Lege Container $CTID an …"
  pct create "$CTID" "local:vztmpl/$TPL" --hostname jarvis --memory "$RAM" --cores "$CORES" --rootfs "$STORE:$DISK" \
      --net0 name=eth0,bridge=vmbr0,ip=dhcp --features nesting=1 --unprivileged 1 --onboot 1 --start 1
  sleep 8; pct exec "$CTID" -- bash -c "apt-get update -qq && apt-get install -y -qq curl ca-certificates >/dev/null"
  say "Starte den Installer im Container …"
  pct exec "$CTID" -- bash -c "curl -fsSL '$RAW' | JARVIS_MODE=server JARVIS_REPO='$REPO' JARVIS_BRANCH='$BRANCH' bash" < "$TTY"
  ok "Fertig. Jarvis läuft im Container $CTID (startet mit dem Host)."; exit 0
fi

if [ "$MODE" = pc ]; then
  warn "Ohne Server läuft Jarvis nur, solange dieser PC an ist."
  warn "Ist der PC aus, kann Jarvis nicht reden: Handy-App, WhatsApp, Telefon und Erinnerungen gehen dann nicht."
  yesno "Trotzdem auf diesem PC installieren?" j || { say "Abgebrochen. Tipp: Ein Raspberry Pi 5 oder alter Mini-PC reicht als Server."; exit 0; }
fi

# ---------- 2. System prüfen ----------
command -v apt-get >/dev/null || die "Dieser Installer unterstützt Debian/Ubuntu/Raspberry Pi OS (apt). Unter Windows: install.ps1 nutzen."
ARCH=$(uname -m); MEM=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
say "System: $(. /etc/os-release; echo "$PRETTY_NAME"), $ARCH, ${MEM} MB RAM"
[ "$MEM" -lt 2500 ] && warn "Wenig Arbeitsspeicher (<2,5 GB): Spracherkennung auf dem Server wird langsam."

# ---------- 3. Funktionen wählen ----------
echo; echo "${c_b}Welche Funktionen willst du?${c_0} (später jederzeit in $ETC/.env nachtragbar)"
F_TG=0; F_WA=0; F_PHONE=0; F_GOOGLE=0; F_EDU=0; F_HM=0; F_EL=0
yesno "Telegram-Bot" j && F_TG=1
yesno "WhatsApp (Jarvis antwortet im Chat, Sprachnachrichten)" j && F_WA=1
yesno "Telefon über FRITZ!Box (Jarvis anrufen, Call Guard) – baut pjsua2, dauert 10-15 Min" n && F_PHONE=1
yesno "Google Kalender & Gmail" n && F_GOOGLE=1
yesno "EduPage (Schule)" n && F_EDU=1
yesno "Homematic-Lampen (CCU)" n && F_HM=1
yesno "ElevenLabs-Stimme (schönere Sprachausgabe)" n && F_EL=1

# ---------- 4. Pakete ----------
say "Installiere Systempakete …"
$SUDO apt-get update -qq
PKGS="git curl ca-certificates sudo python3 python3-venv python3-dev build-essential ffmpeg openssl"
[ $F_WA = 1 ] && PKGS="$PKGS nodejs npm"
[ $F_PHONE = 1 ] && PKGS="$PKGS swig libasound2-dev libssl-dev libopus-dev pkg-config"
# shellcheck disable=SC2086
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $PKGS >/dev/null
ok "Systempakete da"

# ---------- 5. Benutzer & Code ----------
id jarvis >/dev/null 2>&1 || $SUDO useradd -r -m -d /home/jarvis -s /bin/bash jarvis
$SUDO mkdir -p "$DIR" "$ETC" "$DATA"; $SUDO chown jarvis:jarvis "$DIR" "$DATA"
if [ -d "$DIR/.git" ]; then say "Aktualisiere $DIR …"; asj git -C "$DIR" pull -q --ff-only
else say "Lade Jarvis nach $DIR …"; asj git clone -q --depth 1 -b "$BRANCH" "$REPO" "$DIR"; fi
ok "Code in $DIR"

say "Python-Umgebung (dauert ein paar Minuten) …"
asj python3 -m venv "$DIR/.venv"
asj "$DIR/.venv/bin/pip" install -q --upgrade pip wheel
asj "$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"
ok "Python-Pakete installiert"

if [ $F_PHONE = 1 ]; then
  say "Baue pjsua2 (Telefon) – das dauert …"
  T=$(mktemp -d); curl -fsSL "https://github.com/pjsip/pjproject/archive/refs/tags/${PJ_VERSION}.tar.gz" | tar -xz -C "$T"
  ( cd "$T/pjproject-${PJ_VERSION}" && CFLAGS="-fPIC -O2" ./configure --enable-shared --disable-video --disable-sdl >/dev/null \
    && make dep >/dev/null 2>&1 && make -j"$(nproc)" >/dev/null 2>&1 && $SUDO make install >/dev/null && $SUDO ldconfig \
    && cd pjsip-apps/src/swig/python && make >/dev/null 2>&1 && asj "$DIR/.venv/bin/pip" install -q . ) \
    && ok "pjsua2 gebaut" || warn "pjsua2 konnte nicht gebaut werden – Telefon später nachrüsten (siehe README)."
  $SUDO rm -rf "$T"
fi
if [ $F_WA = 1 ]; then say "WhatsApp-Dienst …"; ( cd "$DIR/whatsapp" && asj npm install --silent --omit=dev >/dev/null ) && ok "WhatsApp-Dienst bereit"; fi

# ---------- 6. Einstellungen ----------
if [ ! -f "$ETC/.env" ]; then
  say "Einstellungen anlegen ($ETC/.env) – Eingaben bleiben nur auf diesem Gerät."
  NAME=$(ask "Wie heißt du? (Jarvis nennt dich trotzdem Boss)" "Boss")
  ORT=$(ask "Wohnort (für Wetter, Bus & Bahn)" "München")
  MOBILE=$(ask "Deine Handynummer (für Telefon/WhatsApp, mit Ländervorwahl, ohne + und Leerzeichen)" "")
  ENV=$(mktemp)
  {
    echo "INTERNAL_TOKEN=$(rand 40)"; echo "DASH_KEY=$(rand 22)"; echo "OWNER_NAME=$NAME"; echo "OWNER_MOBILE=$MOBILE"
    if [ $F_TG = 1 ]; then echo "TELEGRAM_TOKEN=$(secret "Telegram-Bot-Token (von @BotFather)")"; echo "TELEGRAM_CHAT_ID=$(ask "Deine Telegram-Chat-ID" "")"; fi
    if [ $F_PHONE = 1 ]; then echo "FRITZ_HOST=$(ask "FRITZ!Box-Adresse" "fritz.box")"; echo "FRITZ_SIP_USER=$(ask "SIP-Benutzer (IP-Telefon in der FRITZ!Box)" "jarvis")"; echo "FRITZ_SIP_PASSWORD=$(secret "SIP-Passwort")"; fi
    if [ $F_EDU = 1 ]; then echo "EDUPAGE_SCHOOL=$(ask "EduPage-Schulkürzel" "")"; echo "EDUPAGE_USER=$(ask "EduPage-Benutzer" "")"; echo "EDUPAGE_PASSWORD=$(secret "EduPage-Passwort")"; fi
    if [ $F_HM = 1 ]; then echo "HOMEMATIC_URL=$(ask "CCU-Adresse" "http://homematic.local:2001")"; fi
    if [ $F_EL = 1 ]; then echo "ELEVENLABS_API_KEY=$(secret "ElevenLabs-API-Key")"; fi
    echo "GEMINI_API_KEY="
  } > "$ENV"
  $SUDO install -m 600 -o jarvis -g jarvis "$ENV" "$ETC/.env"; rm -f "$ENV"
  # Ort -> Koordinaten (OpenStreetMap); sonst Muenchen
  LL=$(curl -fsSL -A "jarvis-installer" "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$ORT")" 2>/dev/null \
       | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d[0]["lat"],d[0]["lon"]) if d else print("48.14 11.58")' 2>/dev/null || echo "48.14 11.58")
  CFGT=$(mktemp); sed -e "s|__ORT__|$ORT|" -e "s|__LAT__|${LL% *}|" -e "s|__LON__|${LL#* }|" "$DIR/deploy/config.example.yaml" > "$CFGT"
  $SUDO install -m 640 -o jarvis -g jarvis "$CFGT" "$ETC/config.yaml"; rm -f "$CFGT"
  ok "Einstellungen gespeichert"
else ok "Vorhandene Einstellungen in $ETC/.env bleiben unverändert"; fi
[ -f "$ETC/lights.json" ] || $SUDO install -m 640 -o jarvis -g jarvis "$DIR/deploy/lights.example.json" "$ETC/lights.json"
[ -f "$ETC/mcp.json" ] || printf '{"mcpServers": {"jarvis": {"command": "%s/.venv/bin/python", "args": ["-m", "jarvis.brain.mcp_server"], "env": {"PYTHONPATH": "%s"}}}}\n' "$DIR" "$DIR" | $SUDO tee "$ETC/mcp.json" >/dev/null
# Jarvis darf nur seine eigenen Dienste neu starten (Watchdog), sonst nichts als root
if [ ! -f /etc/sudoers.d/jarvis-svc ]; then
  T=$(mktemp); sed "s|/opt/jarvis|$DIR|g" "$DIR/deploy/sudoers-jarvis-svc.example" > "$T"
  if $SUDO visudo -cf "$T" >/dev/null 2>&1; then $SUDO install -m 440 "$T" /etc/sudoers.d/jarvis-svc; fi; rm -f "$T"
fi

# ---------- 7. Claude (Gehirn) ----------
if ! asj bash -lc 'command -v claude || test -x ~/.local/bin/claude' >/dev/null 2>&1; then
  say "Installiere die Claude-CLI (das Gehirn) …"
  asj bash -lc 'curl -fsSL https://claude.ai/install.sh | bash' >/dev/null 2>&1 && ok "Claude-CLI installiert" || warn "Claude-CLI konnte nicht installiert werden (siehe README)."
fi

# ---------- 8. Dienste ----------
say "Richte Dienste ein …"
UNITS="jarvis-core.service jarvis-watchdog.service jarvis-watchdog.timer jarvis-backup.service jarvis-backup.timer"
envset() { $SUDO grep -q "^$1=." "$ETC/.env"; }          # Variable gesetzt und nicht leer?
if [ $F_TG = 1 ]; then if envset TELEGRAM_TOKEN; then UNITS="$UNITS jarvis-telegram.service"; else warn "Telegram: kein Token eingetragen – nach dem Eintragen: sudo systemctl enable --now jarvis-telegram"; fi; fi
[ $F_WA = 1 ] && UNITS="$UNITS jarvis-whatsapp.service jarvis-wabot.service"
if [ $F_PHONE = 1 ]; then if envset FRITZ_SIP_PASSWORD; then UNITS="$UNITS jarvis-phone.service"; else warn "Telefon: kein SIP-Passwort – nach dem Eintragen: sudo systemctl enable --now jarvis-phone"; fi; fi
for u in $UNITS; do
  [ -f "$DIR/deploy/$u" ] || continue
  sed "s|/opt/jarvis|$DIR|g" "$DIR/deploy/$u" | $SUDO tee "/etc/systemd/system/$u" >/dev/null
done
$SUDO systemctl daemon-reload
for u in $UNITS; do case "$u" in *.timer|jarvis-core.service|jarvis-telegram.service|jarvis-whatsapp.service|jarvis-wabot.service|jarvis-phone.service) $SUDO systemctl enable --now "$u" >/dev/null 2>&1 || warn "$u startet noch nicht (Einstellungen prüfen)";; esac; done
sleep 4
IP=$(hostname -I 2>/dev/null | awk '{print $1}'); KEY=$($SUDO grep -m1 '^DASH_KEY=' "$ETC/.env" | cut -d= -f2)
if curl -fsS -m 5 "http://127.0.0.1:8080/health" >/dev/null 2>&1; then ok "Jarvis läuft"; else warn "Jarvis antwortet noch nicht – Log: sudo journalctl -u jarvis-core -e"; fi

cat <<EOF

${c_b}Fertig! Nächste Schritte:${c_0}
  1. Claude anmelden (einmalig, mit deinem Claude-Abo):   ${c_c}sudo -u jarvis -i claude${c_0}   → /login, danach /exit
     Danach: ${c_c}sudo systemctl restart jarvis-core${c_0}
  2. Kontrollzentrum:   ${c_c}http://${IP}:8080/control?k=${KEY}${c_0}
  3. Handy-App:         ${c_c}https://${IP}:8443/app?k=${KEY}${c_0}   (Zertifikatswarnung einmal bestätigen)
$( [ $F_WA = 1 ] && echo "  4. WhatsApp koppeln: Kontrollzentrum öffnen oder README → „WhatsApp koppeln“" )
$( [ $F_GOOGLE = 1 ] && echo "  5. Google verbinden: README → „Google einrichten“ (eigenes OAuth-Projekt nötig)" )
  Einstellungen: $ETC/.env  ·  Log: sudo journalctl -u jarvis-core -f  ·  Update: Installer erneut starten
$( [ "$MODE" = pc ] && echo "  ${c_y}Hinweis: Jarvis ist nur erreichbar, solange dieser PC läuft.${c_0}" )
EOF
