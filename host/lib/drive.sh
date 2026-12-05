# shellcheck shell=bash
# shellcheck disable=SC2034  # DRIVE_* und RCLONE_* lesen die einbindenden Skripte und Tests
# Google Drive nur lesend (Spec 057): rclone installieren, Kennung pocket-drive, Dienst pocket-drived ein/aus,
# Statuszeilen für pocket-status. Von setup-host.sh, pocket-status und den Tests eingebunden.
# Erwartet: log, warn; REPO_DIR (nur drive_apply).
#
# Schalter in pocket-concierge.env:
#   POCKET_CONCIERGE_DRIVE=0                  1 = Dienst pocket-drived an (Standard 0 = aus, Credential bleibt)
#   POCKET_CONCIERGE_DRIVE_ROLES=alle         Rollen mit Zugriff (Leerzeichen-Liste; leer oder alle = alle Rollen)
#   POCKET_CONCIERGE_DRIVE_MAX_MB=200         Größte Datei je Abholung
#   POCKET_CONCIERGE_DRIVE_TIMEOUT=600        Zeitlimit je Abholung in Sekunden
#   POCKET_RCLONE_VERSION=1.76.0              Version von rclone (Standard: unten festgelegt)
#   POCKET_RCLONE_SHA256=…                    Pflicht, wenn die Version abweicht (SHA-256 des zip)
# Die Zugangsdaten liefert der Rechte-Broker als Credential-Datei (Dienst pocket-drived, Credential drive);
# PKB_DELIVER_TARGETS bekommt pocket-drived, solange der Schalter an ist (host/lib/broker.sh).

DRIVE_UNIT=pocket-drived.service
DRIVE_SERVICE=pocket-drived
DRIVE_USER=pocket-drive

# Festgelegte Version und Prüfsummen aus SHA256SUMS des Releases (GPG-Signatur des rclone-Schlüssels
# FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA beim Festlegen geprüft, 2026-12-05).
# Beim Anheben: neue Version und SHA-256 eintragen und die Signatur einmal prüfen (docs/anleitung-drive.md).
RCLONE_DEFAULT_VERSION=1.76.0
declare -A RCLONE_DEFAULT_SHA256=(
  [amd64]=b00f00b3266c3764413afe599d3ec316f6f43b3e0ea8a0bc1d186d2133e46df7
  [arm64]=ee169016675e23a69d77240565133ff7dbc9b33d16fa8f7053d4af39f1eaeb78
)

drive_settings() {
  DRIVE_ENABLED="${POCKET_CONCIERGE_DRIVE:-0}"
  [[ $DRIVE_ENABLED == 1 ]] || DRIVE_ENABLED=0
  DRIVE_RUN="${POCKET_DRIVE_RUN:-/run/pocket-drive}"
  RCLONE_VERSION="${POCKET_RCLONE_VERSION:-$RCLONE_DEFAULT_VERSION}"
  RCLONE_SHA256="${POCKET_RCLONE_SHA256:-}"
  RCLONE_PREFIX="${POCKET_RCLONE_PREFIX:-/usr/local/lib/rclone}"
  RCLONE_BIN_LINK="${POCKET_RCLONE_BIN_LINK:-/usr/local/bin/rclone}"
  RCLONE_URL="${POCKET_RCLONE_URL:-https://downloads.rclone.org}"
}

rclone_arch() {
  case "$(uname -m)" in
    x86_64|amd64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) return 1 ;;
  esac
}

# Erwartete SHA-256 für Version und Architektur. Abweichende Version nur mit POCKET_RCLONE_SHA256.
rclone_expected_sha() {
  local arch="$1"
  if [[ -n $RCLONE_SHA256 ]]; then
    printf '%s\n' "$RCLONE_SHA256"
  elif [[ $RCLONE_VERSION == "$RCLONE_DEFAULT_VERSION" && -n ${RCLONE_DEFAULT_SHA256[$arch]:-} ]]; then
    printf '%s\n' "${RCLONE_DEFAULT_SHA256[$arch]}"
  else
    return 1
  fi
}

# Lädt die festgelegte Version (offizielles zip), prüft die SHA-256 und installiert nach
# $RCLONE_PREFIX/<version>/rclone, Link $RCLONE_BIN_LINK. Nie ungeprüft „latest“.
rclone_install() {
  local arch expected file tmp dest actual member
  if ! arch="$(rclone_arch)"; then warn "Drive: Architektur $(uname -m) nicht unterstützt"; return 1; fi
  if ! expected="$(rclone_expected_sha "$arch")"; then
    warn "Drive: rclone $RCLONE_VERSION weicht von $RCLONE_DEFAULT_VERSION ab, dafür POCKET_RCLONE_SHA256 setzen"
    return 1
  fi
  [[ $expected =~ ^[0-9a-f]{64}$ ]] || { warn "Drive: erwartete SHA-256 von rclone ungültig"; return 1; }
  dest="$RCLONE_PREFIX/$RCLONE_VERSION"
  if [[ -x $dest/rclone && $(cat "$dest/.sha256" 2>/dev/null) == "$expected" ]]; then
    ln -sfn "$dest/rclone" "$RCLONE_BIN_LINK"
    return 0
  fi
  file="rclone-v${RCLONE_VERSION}-linux-${arch}.zip"
  member="rclone-v${RCLONE_VERSION}-linux-${arch}/rclone"
  log "Drive: rclone $RCLONE_VERSION herunterladen und prüfen"
  tmp="$(mktemp -d)"
  if ! curl -fsSL --retry 2 -o "$tmp/$file" "$RCLONE_URL/v$RCLONE_VERSION/$file"; then
    warn "Drive: Download von rclone fehlgeschlagen"; rm -rf "$tmp"; return 1
  fi
  actual="$(sha256sum "$tmp/$file" | cut -d' ' -f1)"
  if [[ $actual != "$expected" ]]; then
    warn "Drive: SHA-256 von $file stimmt nicht ($actual), nicht installiert"; rm -rf "$tmp"; return 1
  fi
  # Entpacken ohne unzip: nur die eine Datei, per Standardbibliothek
  if ! python3 -I -c 'import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z, open(sys.argv[3], "wb") as out:
    out.write(z.read(sys.argv[2]))' "$tmp/$file" "$member" "$tmp/rclone"; then
    warn "Drive: Archiv ohne $member"; rm -rf "$tmp"; return 1
  fi
  mkdir -p "$dest"
  install -m 0755 "$tmp/rclone" "$dest/rclone.new"
  [[ $EUID -ne 0 ]] || chown root:root "$dest/rclone.new"
  mv -f "$dest/rclone.new" "$dest/rclone"
  printf '%s\n' "$expected" > "$dest/.sha256"
  rm -rf "$tmp"
  ln -sfn "$dest/rclone" "$RCLONE_BIN_LINK"
  log "Drive: rclone $RCLONE_VERSION installiert ($dest/rclone, SHA-256 geprüft)"
}

drive_user() {
  id "$DRIVE_USER" >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DRIVE_RUN" \
    --no-create-home --shell /usr/sbin/nologin "$DRIVE_USER"
}

# drive_apply: Dienst ein- oder ausschalten (idempotent). Aus: Dienst angehalten, Credential bleibt beim Broker.
drive_apply() {
  drive_settings
  if [[ $DRIVE_ENABLED != 1 ]]; then
    systemctl disable --now "$DRIVE_UNIT" >/dev/null 2>&1 || true
    log "Drive: aus (POCKET_CONCIERGE_DRIVE=0)"
    return 0
  fi
  if ! rclone_install; then
    warn "Drive: rclone fehlt, pocket-drived nicht gestartet"
    systemctl disable --now "$DRIVE_UNIT" >/dev/null 2>&1 || true
    return 1
  fi
  drive_user
  if ! runuser -u "$DRIVE_USER" -- test -r "$REPO_DIR/host/lib/pocket_drived.py"; then
    warn "Drive: $REPO_DIR ist für $DRIVE_USER nicht lesbar, pocket-drived nicht gestartet"
    return 1
  fi
  systemctl enable "$DRIVE_UNIT" >/dev/null 2>&1 || { warn "Drive: enable gescheitert"; return 1; }
  systemctl restart "$DRIVE_UNIT" || { warn "Drive: Start gescheitert (journalctl -u $DRIVE_UNIT)"; return 1; }
  log "Drive: an (pocket-drive ls|get; Zugang auf /broker/ als Dienst-Zugang für $DRIVE_SERVICE, Credential drive)"
}

# drive_status: Zeile für pocket-status (nichts, wenn aus und nie benutzt)
drive_status() {
  local state file
  drive_settings
  state="$(systemctl is-active "$DRIVE_UNIT" 2>/dev/null)"
  [[ $DRIVE_ENABLED == 1 || $state == active ]] || return 0
  file="$DRIVE_RUN/status.json"
  if [[ $state != active || ! -r $file ]]; then
    printf 'Drive:   Dienst %s (pocket-drived)\n' "${state:-unbekannt}"
    return 0
  fi
  jq -r '
    def t: (. | strftime("%Y-%m-%d %H:%M"));
    "Drive:   läuft, Zugang \(.credential)" +
    (if .last_fetch then ", letzte Abholung \(.last_fetch.time | t) (\(.last_fetch.identity), \(.last_fetch.bytes) Bytes)" else "" end) +
    (if .last_error then "\n  letzter Fehler \(.last_error.time | t): \(.last_error.message)" else "" end)' \
    "$file" 2>/dev/null || printf 'Drive:   läuft (Status nicht lesbar)\n'
}
