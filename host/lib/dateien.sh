# shellcheck shell=bash
# shellcheck disable=SC2034  # FILES_* lesen setup-host.sh, pocket-status und die Tests
# Ablage für Dateien (Spec 058): ein festes Verzeichnis, das pocket-server (Seite /concierge/dateien/) und alle
# Rollen lesen und schreiben. Von setup-host.sh, pocket-status und den Tests eingebunden. Erwartet: log, warn.
#
# Schalter in pocket-concierge.env:
#   POCKET_CONCIERGE_FILES=1                       0 = Seite und Upload-Location aus (Daten bleiben)
#   POCKET_CONCIERGE_FILES_DIR=/srv/pocket-concierge/dateien
#   POCKET_CONCIERGE_FILES_MAX_MB=200              Grenze je Datei (pocket-server und Frontdoor)
#
# Rechte: Eigentümer ist die Agenten-Kennung (Rollen und pocket-server laufen bei H0 und H1 unter ihr), Gruppe
# pocket-dateien, Modus 2770 (setgid: neue Dateien und Ordner erben die Gruppe). Spätere eigene Kennungen
# (z. B. pocket-server bei H1b) bekommen nur die Gruppe. Feste Unterordner eingang/ und ergebnisse/ als stabile
# Pfade für Rollen und künftige Geräte; weitere Unterordner sind frei.

FILES_GROUP=pocket-dateien
FILES_DIR_MODE=2770
FILES_SUBDIRS=(eingang ergebnisse)

files_settings() {
  FILES_ENABLED="${POCKET_CONCIERGE_FILES:-1}"
  [[ $FILES_ENABLED == 0 ]] || FILES_ENABLED=1
  FILES_DIR="${POCKET_CONCIERGE_FILES_DIR:-/srv/pocket-concierge/dateien}"
  if ! [[ $FILES_DIR =~ ^/[A-Za-z0-9._/-]+$ && $FILES_DIR != *..* && $FILES_DIR != / ]]; then
    warn "POCKET_CONCIERGE_FILES_DIR='$FILES_DIR' ungültig (absoluter Pfad aus A–Z, a–z, 0–9 und ._/-), nehme /srv/pocket-concierge/dateien"
    FILES_DIR=/srv/pocket-concierge/dateien
  fi
  FILES_DIR="${FILES_DIR%/}"
  FILES_MAX_MB="${POCKET_CONCIERGE_FILES_MAX_MB:-200}"
  if ! [[ $FILES_MAX_MB =~ ^[0-9]{1,5}$ && $FILES_MAX_MB -ge 1 && $FILES_MAX_MB -le 10240 ]]; then
    warn "POCKET_CONCIERGE_FILES_MAX_MB='$FILES_MAX_MB' ungültig (1 bis 10240), nehme 200"
    FILES_MAX_MB=200
  fi
  # Wert für die Units: leer = Seite aus (pocket-server antwortet 503, Rollen sehen keine Variable)
  FILES_UNIT_DIR="$FILES_DIR"
  ((FILES_ENABLED)) || FILES_UNIT_DIR=""
}

# Gruppe, Mitgliedschaft der Agenten-Kennung, Verzeichnis mit Unterordnern. Beliebig oft aufrufbar; Inhalte
# werden nie angefasst (kein rekursives chown/chmod).
# files_apply <agenten-kennung>
files_apply() {
  local agent="$1" d
  files_settings
  if ((FILES_ENABLED == 0)); then
    log "Dateien: abgeschaltet (POCKET_CONCIERGE_FILES=0), $FILES_DIR bleibt unverändert"
    return 0
  fi
  if ! getent group "$FILES_GROUP" >/dev/null 2>&1; then
    groupadd --system "$FILES_GROUP" || { warn "Dateien: Gruppe $FILES_GROUP nicht angelegt"; return 1; }
    log "Dateien: Gruppe $FILES_GROUP angelegt"
  fi
  if ! id -nG "$agent" 2>/dev/null | tr ' ' '\n' | grep -qx "$FILES_GROUP"; then
    usermod -a -G "$FILES_GROUP" "$agent" || warn "Dateien: $agent nicht in $FILES_GROUP aufgenommen"
  fi
  mkdir -p "$(dirname "$FILES_DIR")"
  for d in "$FILES_DIR" "${FILES_SUBDIRS[@]/#/$FILES_DIR/}"; do
    if [[ -L $d ]]; then
      warn "Dateien: $d ist ein Symlink, nicht verändert"
      return 1
    fi
    mkdir -p "$d"
    chown "$agent:$FILES_GROUP" "$d"
    chmod "$FILES_DIR_MODE" "$d"
  done
  log "Dateien: Ablage $FILES_DIR ($agent:$FILES_GROUP, $FILES_DIR_MODE), bis $FILES_MAX_MB MB je Datei"
}

# Eine Zeile für pocket-status
files_status() {
  local free n
  files_settings
  if ((FILES_ENABLED == 0)); then
    printf 'Dateien: aus (POCKET_CONCIERGE_FILES=0)\n'
    return 0
  fi
  if [[ ! -d $FILES_DIR ]]; then
    printf 'Dateien: %s fehlt (sudo pocket-update)\n' "$FILES_DIR"
    return 0
  fi
  free="$(df -h --output=avail "$FILES_DIR" 2>/dev/null | tail -n 1 | tr -d ' ')"
  n="$(find "$FILES_DIR" -type f ! -name '.*' 2>/dev/null | wc -l)"
  printf 'Dateien: %s, %s Dateien, frei %s, bis %s MB je Upload\n' "$FILES_DIR" "$n" "${free:-?}" "$FILES_MAX_MB"
}
