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
#   3. Ein Arbeitsverzeichnis pro Rolle mit inbox/, ggf. aus einem eigenen Repo
#   4. Hilfsprogramme nach /usr/local/bin
#   5. systemd-Units: eine Sitzung pro Rolle, Inbox-Watcher, Timer fürs Wartungsfenster

set -euo pipefail

ENV_FILE="${POCKET_CONCIERGE_ENV_FILE:-/etc/pocket-concierge/pocket-concierge.env}"
REPOS_FILE="${POCKET_CONCIERGE_REPOS_FILE:-/etc/pocket-concierge/role-repos}"
TS_KEY_FILE="${POCKET_CONCIERGE_TS_KEY_FILE:-/etc/pocket-concierge/tailscale-authkey}"
HOST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() { printf '[pocket-setup] %s\n' "$*"; }
warn() { printf '[pocket-setup] WARNUNG: %s\n' "$*" >&2; }

[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen (sudo)." >&2; exit 1; }
[[ -r $ENV_FILE ]] || { echo "Konfiguration fehlt: $ENV_FILE" >&2; exit 1; }

# shellcheck source=/dev/null
source "$ENV_FILE"
: "${POCKET_CONCIERGE_USER:?POCKET_CONCIERGE_USER fehlt in $ENV_FILE}"
: "${POCKET_CONCIERGE_ROLES:?POCKET_CONCIERGE_ROLES fehlt in $ENV_FILE}"
SWAP_GB="${POCKET_CONCIERGE_SWAP_GB:-2}"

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
for pkg in git tmux inotify-tools curl jq gh; do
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

for unit in "$HOST_DIR"/systemd/*; do
  sed -e "s/@USER@/$POCKET_CONCIERGE_USER/g" \
      -e "s/@NIGHTLY_TIME@/$NIGHTLY_TIME/g" \
      -e "s/@MAINTENANCE_TIME@/$MAINTENANCE_TIME/g" \
      -e "s/@REBOOT_TIME@/$REBOOT_TIME/g" \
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
systemctl enable --now pocket-nightly.timer pocket-maintenance.timer pocket-reboot.timer >/dev/null
systemctl restart pocket-nightly.timer pocket-maintenance.timer pocket-reboot.timer

log "Fertig. Rollen: $POCKET_CONCIERGE_ROLES"
log "Wartungsfenster: Nachtwartung $NIGHTLY_TIME, Update $MAINTENANCE_TIME, Reboot-Prüfung $REBOOT_TIME"
cat <<EOF

Nächste Schritte (einmalig):
  1. Von einem Gerät in deinem Tailnet: ssh $POCKET_CONCIERGE_USER@${POCKET_CONCIERGE_HOSTNAME:-pocket-concierge}
     Dann je Rolle anmelden:
       tmux -L pocket-<rolle> attach      (Abmelden vom Fenster: Strg+b, dann d)
     In der Sitzung /login ausführen und die Rückfrage für Remote Control bestätigen.
  2. In der Claude-App die Sitzung "concierge" öffnen.
  Status:  pocket-status
EOF
