#!/usr/bin/env bash
# Richtet einen Pocket-Concierge-Host ein. Idempotent: darf beliebig oft laufen.
#
# Läuft als root. Liest /etc/pocket-concierge/pocket-concierge.env (von Pulumi bzw. Cloud-Init
# geschrieben) und optional /etc/pocket-concierge/role-repos (Zeilen "rolle=git-url").
#
# Was passiert:
#   1. Pakete und Swap
#   1b. Tailscale: Beitritt zum Tailnet mit Tailscale SSH (einziger Zugang von außen)
#   2. Claude Code für den Pocket-Concierge-Benutzer (offizieller Installer)
#   2b. Optional Node.js (POCKET_CONCIERGE_NODE_MAJOR), z. B. zum Bauen von Webseiten der Rollen
#   3. Ein Arbeitsverzeichnis pro Rolle mit inbox/, ggf. aus einem eigenen Repo
#   4. Hilfsprogramme nach /usr/local/bin
#   5. systemd-Units: eine Sitzung pro Rolle, Inbox-Watcher, Timer fürs Wartungsfenster, für Erinnerungen und
#      fürs Quota-Management; Statuszeile von Claude Code für den Quota-Stand (Spec 003)
#   6. POC-Server (pocket-server): Python-Umgebung, Konfiguration, Dienst, tailscale serve,
#      auf Wunsch (POCKET_CONCIERGE_SERVER_FUNNEL=1) tailscale funnel nur für die Web-UI (Spec 008)
#   6b. Frontdoor (Spec 011): eigene nginx-Instanz vor pocket-server und den Webseiten der Rollen
#      (sites.d, pocket-site); tailscale serve und Funnel zeigen auf sie, im Rückfall auf pocket-server.
#      Mit POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443 und Anmeldemodus github: ein gemeinsamer Eingang auf 443,
#      Zone aus den Kopfzeilen von tailscaled (Spec 015, Teil B). Adresse für den GitHub-Rückruf: web-origin.env
#   7. Rechte-Broker (Spec 005, POCKET_CONCIERGE_BROKER=1 Standard): Systemnutzer pocket-broker und openbao,
#      OpenBao (festgelegte Version, Signatur und SHA-256 geprüft, nur Unix-Socket), pocket-broker, Spool;
#      Seite /broker/ nur im Tailnet. OpenBao bleibt uninitialisiert, bis der Nutzer es auf /broker/ einrichtet.
#   6a. Architektur-Seite (Spec 019, POCKET_CONCIERGE_ARCHITEKTUR=1 Standard): Java, Graphviz, markdown-it-py aus apt,
#      plantuml.jar (MIT, Version und SHA-256 aus tools/plantuml/plantuml.lock), Seite /architektur/ (Zone public),
#      pocket-architektur.timer baut jede Minute bei neuem Commit
#   6c. Bilderrahmen-Upload (Spec 020, POCKET_CONCIERGE_FRAME_PUSH, Standard aus): pocket-frame-push.service,
#       dazu Kartenverteiler (Spec 023, POCKET_CONCIERGE_KARTEN, Standard an; PicPak im Schatten),
#      Identität dienst:pocket-frame-push beim Broker
#   4c. Ablage für Dateien (Spec 058, POCKET_CONCIERGE_FILES=1 Standard): Verzeichnis (Standard
#      /srv/pocket-concierge/dateien, Agenten-Kennung:pocket-dateien, 2770, Unterordner eingang/ und ergebnisse/),
#      Pfad an pocket-server (PDC_FILES_DIR) und Rollen (POCKET_FILES_DIR), Seite /concierge/dateien/
#   7b. Rückbau Google Drive (Spec 057, zurückgebaut): Reste entfernen, falls vorhanden
#   8. Härtung H1 (Spec 016, POCKET_CONCIERGE_HARDENING=1, Standard 0): nur wenn die Admin-Kennung bestätigt ist
#      (Vorbedingungen in Abschnitt 4b): Agenten-Kennung ohne allgemeines sudo, sudoers-Allowlist, root-Helfer
#      pocket-privd, Frontdoor unter eigener Kennung. Schalter 0 nach früherer Aktivierung: Rückweg.
#   9. Netzgrenze (Spec 064, POCKET_CONCIERGE_NETZGRENZE=1, Standard 0, empfohlen 1 für neue Server): UFW lässt
#      eingehend nur tailscale0 und den UDP-Port von Tailscale zu, sshd ohne Root-Login und Passwort. Nur wenn
#      Tailscale verbunden ist. Schalter 0 nimmt nichts zurück; Rückweg nur bewusst: sudo pocket-netzgrenze aus.
#      Auf bestehenden Servern lieber von Hand mit Totmannschalter: sudo pocket-netzgrenze an --probe 300

set -euo pipefail

ENV_FILE="${POCKET_CONCIERGE_ENV_FILE:-/etc/pocket-concierge/pocket-concierge.env}"
REPOS_FILE="${POCKET_CONCIERGE_REPOS_FILE:-/etc/pocket-concierge/role-repos}"
TS_KEY_FILE="${POCKET_CONCIERGE_TS_KEY_FILE:-/etc/pocket-concierge/tailscale-authkey}"
HOST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null  # host/lib/funnel.sh (Prüfungen für Funnel)
source "$HOST_DIR/lib/funnel.sh"
# shellcheck source=/dev/null  # host/lib/frontdoor.sh (Frontdoor, Spec 011)
source "$HOST_DIR/lib/frontdoor.sh"
# shellcheck source=/dev/null  # host/lib/broker.sh (Rechte-Broker, Spec 005)
source "$HOST_DIR/lib/broker.sh"
# shellcheck source=/dev/null  # host/lib/weblogin.sh (Anmeldemodus, GitHub-Zugangsdaten, Adresse; Spec 015)
source "$HOST_DIR/lib/weblogin.sh"
# shellcheck source=/dev/null  # host/lib/hardening.sh (Härtung H1, Spec 016)
source "$HOST_DIR/lib/hardening.sh"
# shellcheck source=/dev/null  # host/lib/framepush.sh (Bilderrahmen-Upload, Spec 020)
source "$HOST_DIR/lib/framepush.sh"
# shellcheck source=/dev/null  # host/lib/karten.sh (Kartenverteiler, Spec 023)
source "$HOST_DIR/lib/karten.sh"
# shellcheck source=/dev/null  # host/lib/eingang.sh (Eingangs-Queue, Spec 024)
source "$HOST_DIR/lib/eingang.sh"
# shellcheck source=/dev/null  # host/lib/architektur.sh (Architektur-Seite, Spec 019)
source "$HOST_DIR/lib/architektur.sh"
# shellcheck source=/dev/null  # host/lib/dateien.sh (Ablage für Dateien, Spec 058)
source "$HOST_DIR/lib/dateien.sh"
# shellcheck source=/dev/null  # host/lib/netzgrenze.sh (Netzgrenze, Spec 064)
source "$HOST_DIR/lib/netzgrenze.sh"
# shellcheck source=/dev/null  # host/lib/rueckbau.sh (Reste zurückgenommener Teile, z. B. Spec 057)
source "$HOST_DIR/lib/rueckbau.sh"

log() { printf '[pocket-setup] %s\n' "$*"; }
warn() { printf '[pocket-setup] WARNUNG: %s\n' "$*" >&2; }

[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen (sudo)." >&2; exit 1; }
[[ -r $ENV_FILE ]] || { echo "Konfiguration fehlt: $ENV_FILE" >&2; exit 1; }

# shellcheck source=/dev/null
source "$ENV_FILE"
: "${POCKET_CONCIERGE_USER:?POCKET_CONCIERGE_USER fehlt in $ENV_FILE}"
: "${POCKET_CONCIERGE_ROLES:?POCKET_CONCIERGE_ROLES fehlt in $ENV_FILE}"
SWAP_GB="${POCKET_CONCIERGE_SWAP_GB:-2}"
SERVER_ENABLED="${POCKET_CONCIERGE_SERVER:-1}"
SERVER_PORT="${POCKET_CONCIERGE_SERVER_PORT:-8000}"
# shellcheck disable=SC2034  # liest serve_tailnet aus host/lib/funnel.sh
SERVER_SERVE="${POCKET_CONCIERGE_SERVER_SERVE:-tailscale}"
SERVER_FUNNEL="${POCKET_CONCIERGE_SERVER_FUNNEL:-0}"
SERVER_PUBLIC_PORT="${POCKET_CONCIERGE_SERVER_PUBLIC_PORT:-}"
FUNNEL_PORT="${POCKET_CONCIERGE_SERVER_FUNNEL_PORT:-8443}"
REPO_DIR="$(dirname "$HOST_DIR")"
CONF_DIR="$(dirname "$ENV_FILE")"

id "$POCKET_CONCIERGE_USER" >/dev/null 2>&1 || { echo "Benutzer $POCKET_CONCIERGE_USER existiert nicht." >&2; exit 1; }
USER_HOME="$(getent passwd "$POCKET_CONCIERGE_USER" | cut -d: -f6)"
ROLES_DIR="$USER_HOME/roles"

# runuser statt sudo: sudo prüft auch das Konto von root. Hetzner markiert das
# Root-Passwort als abgelaufen (Änderung beim ersten Konsolen-Login); sudo bricht
# dann mit „Account or password is expired“ ab.
as_user() { (cd "$USER_HOME" && runuser -u "$POCKET_CONCIERGE_USER" -- env HOME="$USER_HOME" USER="$POCKET_CONCIERGE_USER" LOGNAME="$POCKET_CONCIERGE_USER" "$@"); }

# --- 1. Pakete und Swap -------------------------------------------------------
log "Pakete"
export DEBIAN_FRONTEND=noninteractive
missing=()
# libopus0: pocket-server dekodiert Opus-Aufnahmen des Playdate per ctypes (Spec 049)
# openssl: bezeugte Inbox-Absender (Spec 069, Ed25519 im Broker und in pocket-inbox verify)
for pkg in git tmux inotify-tools curl jq gh python3-venv libopus0 openssl; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if ((${#missing[@]})); then
  apt-get update -qq
  apt-get install -y -qq "${missing[@]}"
fi

# Ohne Pipe: grep -q würde swapon mit SIGPIPE beenden, und pipefail meldet dann fälschlich „kein Swap“.
if [[ $SWAP_GB -gt 0 && -z $(swapon --show=NAME --noheadings) && ! -e /swapfile ]]; then
  log "Swap ${SWAP_GB} GB"
  fallocate -l "${SWAP_GB}G" /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# --- 1b. Tailscale --------------------------------------------------------------
if ! command -v tailscale >/dev/null 2>&1; then
  log "Tailscale installieren"
  curl -fsSL https://tailscale.com/install.sh | sh
fi
systemctl enable --now tailscaled >/dev/null 2>&1 || true

if tailscale status >/dev/null 2>&1; then
  log "Tailscale ist verbunden: $(tailscale ip -4 2>/dev/null | head -1)"
  rm -f "$TS_KEY_FILE"
elif [[ -s $TS_KEY_FILE ]]; then
  log "Tailscale: dem Tailnet beitreten"
  ts_key="$(tr -d '[:space:]' < "$TS_KEY_FILE")"
  if tailscale up --authkey="$ts_key" --ssh --hostname="${POCKET_CONCIERGE_HOSTNAME:-pocket-concierge}"; then
    rm -f "$TS_KEY_FILE"   # Einmal-Schlüssel nach Gebrauch entfernen
    log "Tailscale verbunden: $(tailscale ip -4 2>/dev/null | head -1)"
  else
    warn "Tailscale-Beitritt fehlgeschlagen (Auth-Key abgelaufen oder schon benutzt?). Neuen Key nach $TS_KEY_FILE schreiben und dieses Skript erneut ausführen."
  fi
  unset ts_key
else
  warn "Kein Tailscale-Auth-Key gefunden ($TS_KEY_FILE). Der Server ist dann nur über die Hetzner-Konsole erreichbar."
fi

# --- 2. Claude Code -----------------------------------------------------------
if [[ -x $USER_HOME/.local/bin/claude ]]; then
  log "Claude Code ist installiert (aktualisiert sich selbst)"
else
  log "Claude Code installieren"
  as_user bash -c 'curl -fsSL https://claude.ai/install.sh | bash'
fi
# shellcheck disable=SC2016  # \$HOME soll erst in der Shell des Benutzers aufgelöst werden
as_user bash -c 'grep -q ".local/bin" ~/.profile 2>/dev/null || echo "export PATH=\"\$HOME/.local/bin:\$PATH\"" >> ~/.profile'

# --- 2b. Node.js (optional, z. B. für Webseiten von Rollen) -------------------
# POCKET_CONCIERGE_NODE_MAJOR=24 in pocket-concierge.env: offizielles Linux-Tarball von
# nodejs.org (neueste Version dieser Hauptversion), SHA256 gegen SHASUMS256.txt geprüft,
# entpackt nach ~/.local/opt/node-vX, Links in ~/.local/bin. Ist die Hauptversion schon
# da, passiert nichts (Updates: Version in ~/.local/opt löschen und Setup erneut laufen lassen).
NODE_MAJOR="${POCKET_CONCIERGE_NODE_MAJOR:-}"
if [[ -n $NODE_MAJOR ]]; then
  if [[ ! $NODE_MAJOR =~ ^[0-9]{2}$ ]]; then
    warn "POCKET_CONCIERGE_NODE_MAJOR='$NODE_MAJOR' ist keine Hauptversion (z. B. 24), Node übersprungen"
  else
    node_have=""
    [[ -x $USER_HOME/.local/bin/node ]] && node_have="$(as_user "$USER_HOME/.local/bin/node" --version 2>/dev/null || true)"
    if [[ $node_have == v$NODE_MAJOR.* ]]; then
      log "Node.js $node_have ist installiert"
    else
      log "Node.js $NODE_MAJOR installieren"
      node_tmp="$(mktemp -d)"
      node_base="https://nodejs.org/dist/latest-v$NODE_MAJOR.x"
      node_ok=0
      if curl -fsSL "$node_base/SHASUMS256.txt" -o "$node_tmp/SHASUMS256.txt"; then
        node_file="$(grep -oE "node-v$NODE_MAJOR\.[0-9]+\.[0-9]+-linux-x64\.tar\.xz" "$node_tmp/SHASUMS256.txt" | head -1 || true)"
        if [[ -n $node_file ]] && curl -fsSL "$node_base/$node_file" -o "$node_tmp/$node_file" \
          && (cd "$node_tmp" && grep " $node_file\$" SHASUMS256.txt | sha256sum -c --quiet -); then
          chmod 755 "$node_tmp" && chmod 644 "$node_tmp/$node_file"
          node_dir="${node_file%.tar.xz}"
          as_user mkdir -p "$USER_HOME/.local/opt" "$USER_HOME/.local/bin"
          as_user tar -xJf "$node_tmp/$node_file" -C "$USER_HOME/.local/opt"
          as_user ln -sfn "$USER_HOME/.local/opt/$node_dir" "$USER_HOME/.local/opt/node"
          for b in node npm npx corepack; do
            as_user ln -sfn "$USER_HOME/.local/opt/node/bin/$b" "$USER_HOME/.local/bin/$b"
          done
          node_ok=1
        fi
      fi
      rm -rf "$node_tmp"
      if ((node_ok)); then log "Node.js installiert: $node_dir"; else warn "Node.js $NODE_MAJOR: Download oder Prüfsumme fehlgeschlagen, nichts installiert"; fi
    fi
  fi
fi

# --- 3. Rollen ----------------------------------------------------------------
# Rollentyp je Rolle (Vorlage): POCKET_CONCIERGE_ROLE_TYPES="rolle=typ ...", Typen = Ordner unter templates/
declare -A TYPE_FOR=()
for pair in ${POCKET_CONCIERGE_ROLE_TYPES:-}; do
  [[ $pair == *=* ]] && TYPE_FOR["${pair%%=*}"]="${pair#*=}"
done

declare -A REPO_FOR=()
if [[ -r $REPOS_FILE ]]; then
  while IFS='=' read -r role url; do
    [[ -z $role || $role == \#* ]] && continue
    REPO_FOR["$role"]="$url"
  done < "$REPOS_FILE"
fi

as_user mkdir -p "$ROLES_DIR"
for role in $POCKET_CONCIERGE_ROLES; do
  [[ $role =~ ^[a-z][a-z0-9-]{0,30}$ ]] || { warn "Ungültiger Rollenname '$role', übersprungen"; continue; }
  dir="$ROLES_DIR/$role"

  if [[ ! -d $dir && -n ${REPO_FOR[$role]:-} ]]; then
    log "Rolle $role: Repo klonen"
    if ! as_user git clone --quiet "${REPO_FOR[$role]}" "$dir"; then
      warn "Klonen für $role fehlgeschlagen (Deploy-Key hinterlegt?). Leeres Verzeichnis wird angelegt; nach dem Einrichten des Keys das Verzeichnis löschen und dieses Skript erneut ausführen."
    fi
  fi

  as_user mkdir -p "$dir/inbox/done" "$dir/inbox/parked"

  if [[ ! -e $dir/CLAUDE.md ]]; then
    template="$HOST_DIR/templates/role/CLAUDE.md"
    role_type="${TYPE_FOR[$role]:-}"
    if [[ $role == concierge ]]; then
      template="$HOST_DIR/templates/concierge/CLAUDE.md"
    elif [[ -n $role_type && -r $HOST_DIR/templates/$role_type/CLAUDE.md ]]; then
      template="$HOST_DIR/templates/$role_type/CLAUDE.md"
    elif [[ -n $role_type ]]; then
      warn "Unbekannter Rollentyp '$role_type' für $role, nehme die allgemeine Vorlage"
    fi
    log "Rolle $role: CLAUDE.md aus Vorlage"
    sed -e "s/@ROLE@/$role/g" -e "s/@ROLES@/$POCKET_CONCIERGE_ROLES/g" "$template" | as_user tee "$dir/CLAUDE.md" >/dev/null
  fi

  # Inboxen und lokale Notizen gehören nie in ein Repo.
  if [[ -d $dir/.git ]]; then
    exclude="$dir/.git/info/exclude"
    for pattern in inbox/ lokal/; do
      grep -qx "$pattern" "$exclude" 2>/dev/null || echo "$pattern" | as_user tee -a "$exclude" >/dev/null
    done
  fi
done

# --- 4. Hilfsprogramme --------------------------------------------------------
log "Hilfsprogramme"
for tool in "$HOST_DIR"/bin/*; do
  chmod 755 "$tool"
  ln -sfn "$tool" "/usr/local/bin/$(basename "$tool")"
done

# --- 4b. Härtung H1 (Spec 016): Vorbedingungen, noch ohne Änderung -------------------
# Setzt HARDENING_ACTIVE und FRONTDOOR_RUN_USER (mit H1 eigene Kennung pocket-frontdoor, sonst wie bisher).
hardening_settings
hardening_preflight "$REPO_DIR" || true
if ((HARDENING_ACTIVE)); then
  hardening_frontdoor_user || warn "Härtung: Kennung pocket-frontdoor nicht angelegt"
fi

# --- 4c. Ablage für Dateien (Spec 058) ------------------------------------------------
# Vor den Units: Pfad und Grenze gehen als @FILES_DIR@ und @FILES_MAX_MB@ in pocket-server und die Rollen.
files_apply "$POCKET_CONCIERGE_USER" || warn "Dateien: Ablage nicht vollständig eingerichtet"

# --- 5. systemd ---------------------------------------------------------------
log "systemd-Units"
# Zeiten des Wartungsfensters (HH:MM, Serverzeit), optional aus maintenance.env
MAINT_ENV_FILE="$(dirname "$ENV_FILE")/maintenance.env"
# shellcheck source=/dev/null
[[ -r $MAINT_ENV_FILE ]] && source "$MAINT_ENV_FILE"
check_time() {
  local name="$1" value="$2" default="$3"
  if [[ $value =~ ^([01]?[0-9]|2[0-3]):[0-5][0-9]$ ]]; then
    printf '%s\n' "$value"
  else
    warn "$name='$value' ist keine Uhrzeit (HH:MM), nehme $default"
    printf '%s\n' "$default"
  fi
}
NIGHTLY_TIME="$(check_time POCKET_CONCIERGE_NIGHTLY_TIME "${POCKET_CONCIERGE_NIGHTLY_TIME:-03:00}" 03:00)"
MAINTENANCE_TIME="$(check_time POCKET_CONCIERGE_MAINTENANCE_TIME "${POCKET_CONCIERGE_MAINTENANCE_TIME:-04:30}" 04:30)"
REBOOT_TIME="$(check_time POCKET_CONCIERGE_REBOOT_TIME "${POCKET_CONCIERGE_REBOOT_TIME:-05:00}" 05:00)"

# Erinnerungen (Spec 009): Takt (Sekunden) und Zeitzone aus remind.env, zeilenweise gelesen statt per Pipe in $(...),
# damit eine fehlende Datei mit set -euo pipefail nicht das Setup beendet.
REMIND_ENV_FILE="$CONF_DIR/remind.env"
REMIND_TICK=60
REMIND_TZ="${POCKET_CONCIERGE_TZ:-Europe/Berlin}"
if [[ -r $REMIND_ENV_FILE ]]; then
  while IFS='=' read -r key value || [[ -n $key ]]; do
    value="${value//[\"\' $'\r']/}"
    case $key in
      POCKET_CONCIERGE_REMIND_TICK) REMIND_TICK="$value" ;;
      POCKET_CONCIERGE_TZ) REMIND_TZ="$value" ;;
    esac
  done < "$REMIND_ENV_FILE"
fi
[[ -f /usr/share/zoneinfo/$REMIND_TZ ]] || warn "Zeitzone '$REMIND_TZ' (POCKET_CONCIERGE_TZ) unbekannt, Erinnerungen nutzen Europe/Berlin"
case $REMIND_TICK in
  15|20|30) REMIND_CALENDAR="*:*:00/$REMIND_TICK" ;;
  60) REMIND_CALENDAR="*:*:00" ;;
  *) warn "POCKET_CONCIERGE_REMIND_TICK='$REMIND_TICK' nicht erlaubt (15, 20, 30 oder 60 Sekunden), nehme 60"
     REMIND_TICK=60; REMIND_CALENDAR="*:*:00" ;;
esac

[[ $SERVER_PORT =~ ^[0-9]{2,5}$ ]] || { warn "POCKET_CONCIERGE_SERVER_PORT='$SERVER_PORT' ungültig, nehme 8000"; SERVER_PORT=8000; }
# Öffentlicher Eingang (Spec 008): eigener lokaler Socket, nur für tailscale funnel.
if [[ -n $SERVER_PUBLIC_PORT ]] && ! [[ $SERVER_PUBLIC_PORT =~ ^[0-9]{2,5}$ && $SERVER_PUBLIC_PORT != "$SERVER_PORT" ]]; then
  warn "POCKET_CONCIERGE_SERVER_PUBLIC_PORT='$SERVER_PUBLIC_PORT' ungültig, nehme $((SERVER_PORT + 1))"
  SERVER_PUBLIC_PORT=""
fi
SERVER_PUBLIC_PORT="${SERVER_PUBLIC_PORT:-$((SERVER_PORT + 1))}"
case $FUNNEL_PORT in
  8443|10000|443) ;;   # 443: gemeinsamer Eingang (Spec 015), nur unter Bedingungen, siehe Abschnitt 6
  *) warn "POCKET_CONCIERGE_SERVER_FUNNEL_PORT='$FUNNEL_PORT' nicht erlaubt (8443, 10000 oder 443), nehme 8443"
     FUNNEL_PORT=8443 ;;
esac
UNIT_PUBLIC_PORT=""
[[ $SERVER_FUNNEL == 1 ]] && UNIT_PUBLIC_PORT="$SERVER_PUBLIC_PORT"
frontdoor_settings   # Ports und Pfade der Frontdoor (host/lib/frontdoor.sh)
# Tailnet-Tür (Spec 065): nur hier wird der Schalter übernommen (pocket-site behält den aktiven Stand). Die Datei
# lesen pocket-server, Broker, Kartenverteiler und Queue (EnvironmentFile=-); vor den Neustarts schreiben.
# shellcheck disable=SC2034  # liest host/lib/frontdoor.sh (frontdoor_py)
FRONTDOOR_TAILNET="$FRONTDOOR_TAILNET_WANTED"
TAILNET_ENV_CHANGED=0
tailnet_door_write_env || warn "Tailnet-Tür: $CONF_DIR/tailnet-tuer.env nicht geschrieben"

for unit in "$HOST_DIR"/systemd/*; do
  sed -e "s/@USER@/$POCKET_CONCIERGE_USER/g" \
      -e "s|@USER_HOME@|$USER_HOME|g" \
      -e "s|@REPO_DIR@|$REPO_DIR|g" \
      -e "s/@SERVER_PORT@/$SERVER_PORT/g" \
      -e "s/@PUBLIC_PORT@/$UNIT_PUBLIC_PORT/g" \
      -e "s/@NIGHTLY_TIME@/$NIGHTLY_TIME/g" \
      -e "s/@MAINTENANCE_TIME@/$MAINTENANCE_TIME/g" \
      -e "s/@REBOOT_TIME@/$REBOOT_TIME/g" \
      -e "s|@REMIND_CALENDAR@|$REMIND_CALENDAR|g" \
      -e "s/@FRONTDOOR_USER@/$FRONTDOOR_RUN_USER/g" \
      -e "s|@FILES_DIR@|$FILES_UNIT_DIR|g" \
      -e "s/@FILES_MAX_MB@/$FILES_MAX_MB/g" \
      "$unit" > "/etc/systemd/system/$(basename "$unit")"
done
systemctl daemon-reload

# Reboots löst pocket-reboot.timer aus (mit Verschiebung und Beschäftigt-Prüfung),
# nicht unattended-upgrades.
cat > /etc/apt/apt.conf.d/52pocket-concierge-reboot <<'EOF'
// Von Pocket Concierge verwaltet: Reboots übernimmt pocket-reboot.timer.
Unattended-Upgrade::Automatic-Reboot "false";
EOF

wanted=()
for role in $POCKET_CONCIERGE_ROLES; do wanted+=("pocket-role@$role.service"); done

# Rollen, die nicht mehr konfiguriert sind, anhalten (Daten bleiben erhalten).
while read -r unit _; do
  [[ $unit == pocket-role@*.service ]] || continue
  keep=0
  for w in "${wanted[@]}"; do [[ $w == "$unit" ]] && keep=1; done
  if ((keep == 0)); then
    log "Rolle aus Konfiguration entfernt, halte an: $unit"
    systemctl disable --now "$unit" || true
  fi
done < <(systemctl list-units --all --plain --no-legend 'pocket-role@*' 2>/dev/null)

systemctl enable --now "${wanted[@]}" pocket-watch.service
systemctl restart pocket-watch.service
systemctl enable --now pocket-nightly.timer pocket-maintenance.timer pocket-reboot.timer pocket-remind.timer pocket-quota.timer >/dev/null
systemctl restart pocket-nightly.timer pocket-maintenance.timer pocket-reboot.timer pocket-remind.timer pocket-quota.timer

# Statuszeile von Claude Code (Spec 003): liefert passiv den echten Stand von Fünf-Stunden-Fenster und Woche
# (rate_limits). Nur eintragen, wenn keine eigene Statuszeile gesetzt ist; POCKET_CONCIERGE_QUOTA_STATUSLINE=0
# schaltet das ab. Kaputtes JSON in settings.json wird nicht angefasst.
setup_statusline() {
  local settings="$USER_HOME/.claude/settings.json" current tmp
  if [[ ${POCKET_CONCIERGE_QUOTA_STATUSLINE:-1} != 1 ]]; then
    log "Quota: Statuszeile abgeschaltet (POCKET_CONCIERGE_QUOTA_STATUSLINE=0), Stufen und Warnung ohne Daten"
    return 0
  fi
  as_user mkdir -p "$USER_HOME/.claude"
  if [[ ! -s $settings ]]; then
    printf '{}\n' | as_user tee "$settings" >/dev/null
  fi
  if ! jq -e 'type == "object"' "$settings" >/dev/null 2>&1; then
    warn "Quota: $settings ist kein gültiges JSON, Statuszeile nicht eingetragen"
    return 0
  fi
  current="$(jq -r '.statusLine.command // ""' "$settings" 2>/dev/null || true)"
  if [[ -z $current ]]; then
    tmp="$(mktemp)"
    if jq '.statusLine = {"type": "command", "command": "/usr/local/bin/pocket-quota statusline"}' "$settings" > "$tmp"; then
      as_user tee "$settings" < "$tmp" >/dev/null
      log "Quota: Statuszeile pocket-quota statusline eingetragen (wirkt ab der nächsten Antwort jeder Rolle)"
    fi
    rm -f "$tmp"
  elif [[ $current == *pocket-quota* ]]; then
    log "Quota: Statuszeile ist eingerichtet"
  else
    warn "Quota: eigene Statuszeile in $settings, nicht verändert. Für echte Prozentwerte dort pocket-quota statusline aufrufen (docs/rollen.md, Quota)"
  fi
}
setup_statusline

# --- 6. POC-Server -------------------------------------------------------------
# Web-UI und Geräte-Endpunkte. Lauscht nur an 127.0.0.1, ins Tailnet per tailscale serve (443 → privater
# Port). Funnel nur auf Wunsch und nur auf den eigenen öffentlichen Port, der nur die Web-UI bedient
# (Spec 008). Zugang im Tailnet nur für PDC_ALLOWED_LOGINS, Web-UI nur mit Passwort (server.env).
SERVER_ENV="$CONF_DIR/server.env"
CARD_ENV="$CONF_DIR/card.env"
SERVER_URL="http://127.0.0.1:$SERVER_PORT"
random_token() { head -c 24 /dev/urandom | base64 | tr -d '/+=\n'; }

# Frontdoor (Spec 011): nginx installieren, Konfiguration aus sites.d erzeugen und prüfen, Dienst starten.
# Setzt FRONTDOOR_ACTIVE=1, wenn sie läuft; sonst bleibt alles wie vor Spec 011 (direkt auf pocket-server).
FRONTDOOR_ACTIVE=0
setup_frontdoor() {
  if [[ $FRONTDOOR_ENABLED != 1 ]]; then
    log "Frontdoor: abgeschaltet (POCKET_CONCIERGE_FRONTDOOR=0), tailscale serve zeigt direkt auf pocket-server"
    systemctl disable --now "$FRONTDOOR_UNIT" >/dev/null 2>&1 || true
    return 0
  fi
  mkdir -p "$SITES_DIR"
  chmod 755 "$SITES_DIR"
  if ! frontdoor_install; then
    warn "Frontdoor: nginx nicht nutzbar, tailscale serve zeigt direkt auf pocket-server (nur die Web-UI)."
    return 0
  fi
  if ! frontdoor_apply; then
    if [[ ! -r $FRONTDOOR_DIR/nginx.conf ]]; then
      warn "Frontdoor: keine gültige Konfiguration, tailscale serve zeigt direkt auf pocket-server."
      return 0
    fi
    warn "Frontdoor: läuft mit der bisherigen Konfiguration weiter (Prüfen: sudo pocket-site check)."
  fi
  if ! frontdoor_py validate >/dev/null 2>&1; then
    warn "Frontdoor: ungültige Seiten übersprungen (Details: sudo pocket-site check)"
  fi
  systemctl enable "$FRONTDOOR_UNIT" >/dev/null 2>&1 || true
  # Kennung gewechselt (Härtung H1 an oder aus): nginx unter der neuen Kennung starten
  local pid running_user=""
  pid="$(systemctl show -p MainPID --value "$FRONTDOOR_UNIT" 2>/dev/null || true)"
  [[ $pid =~ ^[1-9][0-9]*$ ]] && running_user="$(ps -o user= -p "$pid" 2>/dev/null | tr -d ' ' || true)"
  if [[ -n $running_user && $running_user != "$FRONTDOOR_RUN_USER" ]]; then
    log "Frontdoor: Neustart unter $FRONTDOOR_RUN_USER (bisher $running_user)"
    systemctl restart "$FRONTDOOR_UNIT" || true
  fi
  if ! systemctl is-active --quiet "$FRONTDOOR_UNIT"; then
    systemctl start "$FRONTDOOR_UNIT" || true
  fi
  if systemctl is-active --quiet "$FRONTDOOR_UNIT"; then
    FRONTDOOR_ACTIVE=1
    if frontdoor_conf_socket; then
      log "Frontdoor: läuft (Tailnet nur am Unix-Socket $FRONTDOOR_TAILNET_SOCKET, Spec 065)"
    elif frontdoor_conf_shared; then
      log "Frontdoor: läuft (ein Eingang 127.0.0.1:$FRONTDOOR_PORT, Zone aus Kopfzeilen)"
    else
      log "Frontdoor: läuft (Tailnet 127.0.0.1:$FRONTDOOR_PORT, öffentlich 127.0.0.1:$FRONTDOOR_PUBLIC_PORT)"
    fi
  else
    warn "Frontdoor: Dienst startet nicht (journalctl -u $FRONTDOOR_UNIT), tailscale serve zeigt direkt auf pocket-server."
  fi
}

write_server_env() {
  cat <<EOF
# Konfiguration des POC-Servers (pocket-server). Nur root lesbar. Nach Änderungen:
#   sudo systemctl restart pocket-server
# Geräte-Token für Geräte wie den Playdate. Die Web-UI braucht im Tailnet keine Anmeldung (Tailscale-Identität),
# öffentlich nur GitHub (Zugangsdaten vom Rechte-Broker).
PDC_TOKEN=$(random_token)
# Tailscale-Logins mit Zugang, kommagetrennt (z. B. du@example.org). Leer = alles gesperrt.
PDC_ALLOWED_LOGINS=
PDC_AGENT=concierge
# Spracherkennung: none | voxtral | faster-whisper | whisper-cli
# Für Voxtral PDC_STT=voxtral setzen; nur dann geht Audio an Mistral. Den Key nicht hier eintragen, sondern im
# Rechte-Broker (/broker/, Vorlage Mistral) und hier nur den Namen des Zugangs (docs/anleitung-transkription.md).
PDC_STT=none
#PDC_VOXTRAL_ZUGANG=mistral
PDC_LANG=de
# Datenpakete für gekoppelte Geräte der Art app (Spec 054, docs/anleitung-karten.md Abschnitt 9); leer = aus
#PDC_PAKETE="name=/absolutes/verzeichnis"
EOF
}

server_venv() {
  local server="$REPO_DIR/server" venv="$REPO_DIR/server/.venv" sum r
  local reqs=(requirements.txt)
  if grep -qs '^PDC_STT=faster-whisper' "$SERVER_ENV"; then reqs+=(requirements-whisper.txt); fi
  sum="$(cd "$server" && cat "${reqs[@]}" | sha256sum | cut -d' ' -f1)"
  if [[ -x $venv/bin/uvicorn && $(cat "$venv/.requirements.sha256" 2>/dev/null) == "$sum" ]]; then
    return 0
  fi
  log "pocket-server: Python-Umgebung ($venv)"
  [[ -x $venv/bin/python ]] || python3 -m venv "$venv" || return 1
  local args=()
  for r in "${reqs[@]}"; do args+=(-r "$server/$r"); done
  "$venv/bin/pip" install --quiet --disable-pip-version-check "${args[@]}" || return 1
  echo "$sum" > "$venv/.requirements.sha256"
}

# Gemeinsamer Eingang auf 443 (Spec 015, Teil B, Nachtrag 2026-11-30): nur mit Funnel, Frontdoor, gültiger
# GitHub-Credential-Datei und einer erfolgreichen Probe-Anmeldung über GitHub (dauerhaft in pocket-server
# vermerkt, /health). Sonst bleibt alles wie bisher (Funnel auf 8443, getrennte Eingänge).
# Setzt ENTRANCE und ggf. FUNNEL_PORT zurück.
ENTRANCE=separate
choose_entrance() {
  [[ $FUNNEL_PORT == 443 ]] || return 0
  local why=""
  if [[ $SERVER_FUNNEL != 1 ]]; then
    why="POCKET_CONCIERGE_SERVER_FUNNEL=1 fehlt"
  elif [[ $FRONTDOOR_ENABLED != 1 ]]; then
    why="die Frontdoor ist abgeschaltet"
  elif ! github_cred_ok; then
    why="$WEB_CRED_PROBLEM"
  elif ! web_health_wait | github_probed; then
    why="noch keine Probe-Anmeldung über GitHub (sudo pocket-web-login check)"
  fi
  if [[ -n $why ]]; then
    warn "Öffentlicher Eingang auf 443 verweigert: $why. Er bleibt auf 8443 (getrennte Eingänge)."
    FUNNEL_PORT=8443
    return 0
  fi
  ENTRANCE=shared
}

# Adresse für den Rückruf von GitHub (PDC_WEB_ORIGIN) aus dem DNS-Namen des Knotens und dem tatsächlich
# eingerichteten öffentlichen Eingang; nur auf dem Server (web-origin.env), nie im Repo.
update_web_origin() {
  local origin="${POCKET_CONCIERGE_WEB_ORIGIN:-}" name port=""
  if [[ -z $origin ]]; then
    command -v tailscale >/dev/null 2>&1 || return 0
    name="$(timeout 10 tailscale status --json 2>/dev/null | node_dns_name)"
    [[ -n $name ]] || return 0
    if [[ $SERVER_FUNNEL == 1 ]] && serve_json | funnel_configured "$FUNNEL_PORT" "$FUNNEL_TARGET_PORT"; then
      port="$FUNNEL_PORT"
    fi
    origin="$(web_origin "$name" "$port")"
  fi
  if write_web_origin "$origin"; then
    log "pocket-server: Adresse für den GitHub-Rückruf: $origin/auth/github/callback (muss in der OAuth App stehen)"
    systemctl try-restart pocket-server.service >/dev/null 2>&1 || true
  fi
}

# --- 6a. Architektur-Seite (Spec 019) ---------------------------------------------------
# Vor der Frontdoor, damit deren Konfiguration die Seite /architektur/ gleich enthält.
arch_apply || true

if [[ $SERVER_ENABLED == 0 ]]; then
  log "pocket-server: abgeschaltet (POCKET_CONCIERGE_SERVER=0)"
  systemctl disable --now pocket-server.service "$FRONTDOOR_UNIT" >/dev/null 2>&1 || true
elif serve_json | funnel_risky; then
  warn "pocket-server: tailscale funnel zeigt auf einen privaten Port ($SERVER_PORT bzw. $FRONTDOOR_PORT), die Geräte-API wäre öffentlich!"
  warn "Dienst angehalten, nichts eingerichtet. Funnel abschalten (tailscale funnel reset) und erneut ausführen."
  warn "Für den öffentlichen Zugang nur zur Web-UI: POCKET_CONCIERGE_SERVER_FUNNEL=1 (docs/poc-setup.md)."
  systemctl disable --now pocket-server.service "$FRONTDOOR_UNIT" >/dev/null 2>&1 || true
else
  # server.env nur einmal anlegen; danach pflegt sie der Nutzer (Token, Allowlist, Provider, Key).
  if [[ ! -e $SERVER_ENV ]]; then
    log "pocket-server: $SERVER_ENV anlegen (Geräte-Token zufällig)"
    (umask 077; write_server_env > "$SERVER_ENV")
  fi
  chown root:root "$SERVER_ENV"
  chmod 600 "$SERVER_ENV"

  # card.env: Karten-Token für pocket-card (Concierge) und Server; das Token bleibt erhalten.
  # Beim ersten Lauf fehlt card.env; sed würde dann mit pipefail das ganze Setup beenden.
  card_token=""
  [[ -r $CARD_ENV ]] && card_token="$(sed -n 's/^PDC_CARD_TOKEN=//p' "$CARD_ENV" | tail -1)"
  [[ -n $card_token ]] || card_token="$(random_token)"
  (umask 027; printf '# Von setup-host.sh verwaltet: Karten-Token für pocket-card.\nPDC_CARD_TOKEN=%s\nPDC_URL=%s\n' \
    "$card_token" "$SERVER_URL" > "$CARD_ENV.tmp")
  unset card_token
  chown "root:$(id -gn "$POCKET_CONCIERGE_USER")" "$CARD_ENV.tmp"
  chmod 640 "$CARD_ENV.tmp"
  mv "$CARD_ENV.tmp" "$CARD_ENV"

  as_user mkdir -p "$USER_HOME/.local/share/pocket-concierge/server"
  if server_venv; then
    systemctl enable pocket-server.service >/dev/null 2>&1
    systemctl restart pocket-server.service
    log "pocket-server: läuft an $SERVER_URL"
  else
    warn "pocket-server: Python-Pakete konnten nicht installiert werden, Dienst nicht gestartet."
  fi
  weblogin_settings
  export WEB_HEALTH_URL="$SERVER_URL/health"
  choose_entrance
  grep -qs '^PDC_ALLOWED_LOGINS=..*' "$SERVER_ENV" ||
    warn "pocket-server: PDC_ALLOWED_LOGINS in $SERVER_ENV ist leer, im Tailnet ist alles gesperrt (403)."
  grep -qs '^PDC_WEB_PASSWORD_HASH=..*\|^PDC_WEB_LOGIN_MODE=' "$SERVER_ENV" &&
    log "pocket-server: PDC_WEB_PASSWORD_HASH und PDC_WEB_LOGIN_MODE in $SERVER_ENV werden nicht mehr genutzt (Web-Passwort entfällt)."
  # Spec 029: Mistral-Key im Klartext in server.env? Nur Hinweis, nichts wird geändert.
  if grep -qs '^MISTRAL_API_KEY=..*' "$SERVER_ENV"; then
    if grep -qs '^PDC_VOXTRAL_ZUGANG=..*' "$SERVER_ENV"; then
      log "pocket-server: MISTRAL_API_KEY in $SERVER_ENV wird ignoriert (Zugang im Rechte-Broker), bitte die Zeile löschen."
    else
      log "pocket-server: MISTRAL_API_KEY steht im Klartext in $SERVER_ENV; besser über den Rechte-Broker (docs/anleitung-transkription.md)."
    fi
  fi
  github_cred_ok ||
    log "pocket-server: öffentlicher Eingang zu, bis die GitHub-Werte im Rechte-Broker eingetragen sind (docs/anleitung-github-login.md)."
  # Rückweg vom gemeinsamen Eingang: Funnel auf die Frontdoor abschalten, bevor 8080 wieder der Tailnet-Block ist
  [[ $ENTRANCE == shared ]] || funnel_release_frontdoor
  export FRONTDOOR_ENTRANCE="$ENTRANCE"
  setup_frontdoor
  if [[ $ENTRANCE == shared ]] && ! { ((FRONTDOOR_ACTIVE)) && frontdoor_conf_shared; }; then
    warn "Frontdoor: gemeinsamer Eingang nicht aktiv, öffentlicher Eingang bleibt auf 8443."
    ENTRANCE=separate FUNNEL_PORT=8443
  fi
  if ((FRONTDOOR_TAILNET_WANTED)) && ! { ((FRONTDOOR_ACTIVE)) && frontdoor_conf_socket; }; then
    warn "Tailnet-Tür: Frontdoor nicht am Unix-Socket aktiv; pocket-server lässt die Tailnet-Identität dann nirgends zu (403)."
    warn "Rückweg: POCKET_CONCIERGE_TAILNET_SOCKET=0 in $ENV_FILE und sudo pocket-update (docs/anleitung-tailnet-tuer.md)"
  fi
  # Ziel für tailscale serve (Tailnet): Socket oder Port der Frontdoor (Spec 065)
  ((FRONTDOOR_ACTIVE)) && SERVE_TAILNET_TARGET="$(frontdoor_tailnet_target)" && export SERVE_TAILNET_TARGET
  # Ziel für Funnel (liest setup_funnel aus host/lib/funnel.sh)
  if [[ $ENTRANCE == shared ]] && frontdoor_conf_socket; then
    export FUNNEL_TARGET_PORT="unix:$FRONTDOOR_TAILNET_SOCKET"
  elif [[ $ENTRANCE == shared ]]; then
    export FUNNEL_TARGET_PORT="$FRONTDOOR_PORT"
  elif ((FRONTDOOR_ACTIVE)) && ! frontdoor_conf_shared; then
    export FUNNEL_TARGET_PORT="$FRONTDOOR_PUBLIC_PORT"
  else
    export FUNNEL_TARGET_PORT="$SERVER_PUBLIC_PORT"
  fi
  serve_tailnet
  setup_funnel
  update_web_origin
fi

# --- 6c. Bilderrahmen-Upload (Spec 020, Standard aus) und Kartenverteiler (Spec 023) --------
# pocket-frame-push bleibt zuständig, bis POCKET_CONCIERGE_KARTEN_PICPAK=upload oder pull gesetzt ist (nur der Nutzer).
if karten_frame_push_wanted; then frame_push_apply || true; fi
karten_apply || true

# --- 6d. Eingangs-Queue (Spec 024, Dienst an, Geräte-Eingänge bleiben auf inbox) ------------------
# Umgeleitet wird nur mit sudo pocket-eingang-mode queue (Nutzer); pocket-update ändert den Schalter nie.
eingang_apply || true

# --- 7. Rechte-Broker (Spec 005) -----------------------------------------------------------
broker_settings
setup_broker || warn "Broker: Einrichtung unvollständig (sudo pocket-broker status)"

# --- 7.1 Tailnet-Tür (Spec 065): Web-Sockets nur für die Frontdoor, wenn sich tailnet-tuer.env geändert hat ----------
if ((TAILNET_ENV_CHANGED)); then
  log "Tailnet-Tür: $( ((FRONTDOOR_TAILNET_WANTED)) && echo an || echo aus); Broker, Kartenverteiler und Queue neu starten"
  systemctl try-restart pocket-broker.service pocket-karten.service pocket-eingang.service >/dev/null 2>&1 ||
    warn "Tailnet-Tür: Neustart von Broker, Kartenverteiler oder Queue fehlgeschlagen"
fi

# --- 7a. MCP-Dienste (Spec 059): .mcp.json jeder Rolle mit den Freigaben im Broker abgleichen ----------
# Nur eigene Einträge (command pocket-mcp); fremde bleiben. Wirkt ab dem nächsten Start der Rolle, der
# ohnehin pocket-mcp einrichten aufruft (ExecStartPre). Broker nicht erreichbar: nichts ändert sich.
if [[ $BROKER_ENABLED == 1 ]]; then
  for role in $POCKET_CONCIERGE_ROLES; do
    [[ -d $USER_HOME/roles/$role ]] || continue
    "$HOST_DIR/bin/pocket-mcp" einrichten --rolle "$role" --dir "$USER_HOME/roles/$role" --warte 15 \
      || warn "MCP: .mcp.json für $role nicht abgeglichen (pocket-mcp einrichten)"
  done
fi

# --- 7b. Rückbau Google Drive (Spec 057, zurückgebaut 2026-12-05, ersetzt durch Spec 058) ---------------
# Reste auf schon aktualisierten Servern entfernen (Dienst, Unit, rclone, Befehl, Credential, Kennung).
drive_remnants_cleanup || true

# --- 8. Härtung H1 (Spec 016) ------------------------------------------------------------
if ((HARDENING_ACTIVE)); then
  hardening_apply || warn "Härtung: nicht vollständig aktiviert (sudo pocket-hardening status)"
elif [[ $HARDENING == 0 && ( -e $HARDENING_DIR/active || -d $HARDENING_DIR/backup ) ]]; then
  hardening_revert
fi

# --- 9. Netzgrenze (Spec 064) --------------------------------------------------------------
# Nur mit Schalter 1 und nur einschalten; nie automatisch zurücknehmen (Rückweg: sudo pocket-netzgrenze aus).
netzgrenze_settings
if [[ $NETZGRENZE == 1 && ! -e $NETZ_ACTIVE ]]; then
  dpkg -s ufw >/dev/null 2>&1 || apt-get install -y -qq ufw || warn "Netzgrenze: ufw nicht installiert"
  netz_problems="$(netzgrenze_problems)"
  if [[ -n $netz_problems ]]; then
    warn "Netzgrenze NICHT eingeschaltet (Aussperren vermeiden), es fehlt:"
    while IFS= read -r line; do warn "  - $line"; done <<<"$netz_problems"
  elif [[ -n $(netzgrenze_public_ssh) ]]; then
    warn "Netzgrenze NICHT eingeschaltet: SSH-Sitzung über das öffentliche Netz offen. Von Hand: sudo pocket-netzgrenze an --probe 300"
  else
    netzgrenze_apply || warn "Netzgrenze: nicht eingeschaltet (sudo pocket-netzgrenze plan)"
  fi
fi

log "Fertig. Rollen: $POCKET_CONCIERGE_ROLES"
log "Wartungsfenster: Nachtwartung $NIGHTLY_TIME, Update $MAINTENANCE_TIME, Reboot-Prüfung $REBOOT_TIME"
log "Erinnerungen: Takt ${REMIND_TICK}s, Zeitzone $REMIND_TZ"
log "Quota: Stand mit pocket-quota status, Statistik mit pocket-quota stats"
cat <<EOF

Nächste Schritte (einmalig):
  1. Von einem Gerät in deinem Tailnet: ssh $POCKET_CONCIERGE_USER@${POCKET_CONCIERGE_HOSTNAME:-pocket-concierge}
     Dann je Rolle anmelden:
       tmux -L pocket-<rolle> attach      (Abmelden vom Fenster: Strg+b, dann d)
     In der Sitzung /login ausführen und die Rückfrage für Remote Control bestätigen.
  2. In der Claude-App die Sitzung "concierge" öffnen.
  3. Web-UI im Tailnet: deinen Tailscale-Login in /etc/pocket-concierge/server.env (PDC_ALLOWED_LOGINS)
     eintragen, dann: sudo pocket-update. Eine Anmeldung braucht es im Tailnet nicht. Adresse: tailscale serve status
     Öffentlich ohne Tailscale (nur über GitHub): docs/anleitung-github-login.md
  4. Webseiten von Rollen hinter der Frontdoor: sudo pocket-site add <name> --static <ordner>
     (docs/rollen.md, Abschnitt „Webseiten von Rollen“)
  5. Rechte-Broker: im Tailnet /broker/ öffnen, einfach bestätigen (Ersteinrichtung), OpenBao initialisieren,
     Unseal-Schlüssel sichern, GitHub-Werte eintragen (docs/anleitung-broker.md). Status: pocket-broker status
  6. Empfohlen: von außen nur noch das Tailnet (docs/anleitung-netzgrenze.md):
       sudo pocket-netzgrenze an --probe 300, in zweiter Sitzung prüfen, dann sudo pocket-netzgrenze bestaetigen
  Status:  pocket-status
EOF
