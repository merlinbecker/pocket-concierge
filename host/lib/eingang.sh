# Eingangs-Queue (Spec 024): Ein/Aus für setup-host.sh, Schalter der Geräte-Eingänge, Statuszeilen.
# Erwartet: log, warn; REPO_DIR bzw. Repo als Argument. Schalter aus pocket-concierge.env:
#   POCKET_CONCIERGE_EINGANG   1 (Standard) = Dienst pocket-eingang an, 0 = aus
# Der Weg der Geräte-Eingänge (PDC_EINGANG_MODE=inbox|queue) steht in eingang-mode.env und wird nur mit
# `sudo pocket-eingang-mode` umgestellt, nie durch pocket-update.
# shellcheck shell=bash

EINGANG_UNIT=pocket-eingang.service

# Pfade (Umgebung POCKET_EINGANG_* nur für Tests)
eingang_settings() {
  EINGANG_CONF_DIR="${POCKET_EINGANG_CONF_DIR:-/etc/pocket-concierge}"
  EINGANG_MODE_FILE="${POCKET_EINGANG_MODE_FILE:-$EINGANG_CONF_DIR/eingang-mode.env}"
  EINGANG_PYTHON="${POCKET_EINGANG_PYTHON:-python3}"
}

# eingang_apply: Unit ein- oder ausschalten (idempotent); den Schalter fasst es nicht an
eingang_apply() {
  eingang_settings
  if [[ ${POCKET_CONCIERGE_EINGANG:-1} == 0 ]]; then
    systemctl disable --now "$EINGANG_UNIT" >/dev/null 2>&1 || true
    log "Eingangs-Queue: aus (POCKET_CONCIERGE_EINGANG=0)"
    [[ $(eingang_mode) == queue ]] && warn "Eingangs-Queue: Schalter steht auf queue, Dienst aus: pocket-server nimmt den heutigen Weg (Rückfall)"
    return 0
  fi
  if [[ ! -x $REPO_DIR/server/.venv/bin/python ]]; then
    warn "Eingangs-Queue: Python-Umgebung des Servers fehlt ($REPO_DIR/server/.venv), Dienst nicht gestartet"
    return 1
  fi
  systemctl enable "$EINGANG_UNIT" >/dev/null 2>&1 || { warn "Eingangs-Queue: enable gescheitert"; return 1; }
  systemctl restart "$EINGANG_UNIT" || { warn "Eingangs-Queue: Start gescheitert (journalctl -u $EINGANG_UNIT)"; return 1; }
  log "Eingangs-Queue: an (/eingang/, pocket-queue, pocket-ausgang); Geräte-Eingänge: $(eingang_mode) (umstellen: sudo pocket-eingang-mode)"
}

# eingang_mode: inbox | queue (fehlt die Datei oder steht Unbekanntes darin: inbox)
eingang_mode() {
  local v=""
  [[ -r ${EINGANG_MODE_FILE:-} ]] && v="$(sed -n 's/^PDC_EINGANG_MODE=//p' "$EINGANG_MODE_FILE" | tail -1 | tr -d '"'"'"' \r')"
  [[ $v == queue ]] && echo queue || echo inbox
}

# eingang_client <repo> <args…>: CLI der Queue (als root zählt die Identität admin)
eingang_client() {
  local repo="$1"; shift
  "$EINGANG_PYTHON" -I "$repo/eingang/pocket_eingang/client.py" "$@"
}

# eingang_probe <repo>: Dienst aktiv und Socket antwortet?
eingang_probe() {
  local repo="$1"
  if ! systemctl is-active --quiet "$EINGANG_UNIT" 2>/dev/null; then
    warn "Probe: $EINGANG_UNIT läuft nicht (sudo pocket-update bzw. POCKET_CONCIERGE_EINGANG=1)"
    return 1
  fi
  if ! eingang_client "$repo" queue status >/dev/null; then
    warn "Probe: Eingangs-Queue antwortet nicht (journalctl -u $EINGANG_UNIT)"
    return 1
  fi
}

# eingang_mode_set <inbox|queue>: Datei schreiben (atomar), pocket-server neu starten
eingang_mode_set() {
  local mode="$1" tmp
  mkdir -p "$(dirname "$EINGANG_MODE_FILE")"
  tmp="$(mktemp "$(dirname "$EINGANG_MODE_FILE")/.eingang-mode.XXXXXX")"
  printf '# Von pocket-eingang-mode verwaltet (Spec 024): Weg der Geräte-Eingänge, inbox = heutiger Weg.\nPDC_EINGANG_MODE=%s\n' \
    "$mode" > "$tmp"
  chmod 644 "$tmp"
  mv -f "$tmp" "$EINGANG_MODE_FILE"
  if systemctl try-restart pocket-server.service; then
    log "pocket-server neu gestartet: Geräte-Eingänge gehen jetzt $( [[ $mode == queue ]] && echo 'in die Eingangs-Queue' || echo 'den heutigen Weg (Inbox)')"
  else
    warn "pocket-server ließ sich nicht neu starten (systemctl status pocket-server)"
    return 1
  fi
}

# eingang_status <repo> [python-aufruf…]: Zeilen für pocket-status
eingang_status() {
  local repo="$1"; shift
  local state
  eingang_settings
  state="$(systemctl is-active "$EINGANG_UNIT" 2>/dev/null)"
  [[ ${POCKET_CONCIERGE_EINGANG:-1} == 0 && $state != active ]] && return 0
  printf 'Eingangs-Queue: Dienst %s, Geräte-Eingänge %s\n' "${state:-unbekannt}" "$(eingang_mode)"
  if [[ $state == active ]]; then
    if (($#)); then
      "$@" "$repo/eingang/pocket_eingang/client.py" queue status 2>/dev/null | sed 's/^/  /'
      "$@" "$repo/eingang/pocket_eingang/client.py" ausgang kurz 2>/dev/null | sed 's/^/  /'
    fi
  fi
  return 0
}
