# Bilderrahmen-Upload (Spec 020): Ein/Aus für setup-host.sh und Statuszeile für pocket-status.
# Erwartet: log, warn; REPO_DIR. Liest POCKET_CONCIERGE_FRAME_PUSH (leer = aus).
# shellcheck shell=bash

FRAME_PUSH_UNIT=pocket-frame-push.service

# frame_push_apply: Unit ein- oder ausschalten (idempotent)
frame_push_apply() {
  local frames="${POCKET_CONCIERGE_FRAME_PUSH:-}"
  if [[ -z ${frames//[[:space:],]/} ]]; then
    systemctl disable --now "$FRAME_PUSH_UNIT" >/dev/null 2>&1 || true
    log "Bilderrahmen-Upload: aus (POCKET_CONCIERGE_FRAME_PUSH leer)"
    return 0
  fi
  if [[ ! -x $REPO_DIR/server/.venv/bin/python ]]; then
    warn "Bilderrahmen-Upload: Python-Umgebung des Servers fehlt ($REPO_DIR/server/.venv), Dienst nicht gestartet"
    systemctl disable --now "$FRAME_PUSH_UNIT" >/dev/null 2>&1 || true
    return 1
  fi
  systemctl enable "$FRAME_PUSH_UNIT" >/dev/null 2>&1 || { warn "Bilderrahmen-Upload: enable gescheitert"; return 1; }
  systemctl restart "$FRAME_PUSH_UNIT" || { warn "Bilderrahmen-Upload: Start gescheitert (journalctl -u $FRAME_PUSH_UNIT)"; return 1; }
  log "Bilderrahmen-Upload: an für ${frames}, Identität beim Broker dienst:pocket-frame-push (Freigabe auf /broker/)"
}

# frame_push_status <repo> <python-aufruf…>: Zeilen für pocket-status (nichts, wenn aus und nie benutzt)
frame_push_status() {
  local repo="$1"; shift
  local lines state
  lines="$("$@" "$repo/server/framepush.py" status 2>/dev/null)" || return 0
  [[ -n $lines ]] || return 0
  if [[ $lines != Bilderrahmen:* ]]; then
    state="$(systemctl is-active "$FRAME_PUSH_UNIT" 2>/dev/null)"
    printf 'Bilderrahmen: Dienst %s (dienst:pocket-frame-push)\n' "${state:-unbekannt}"
  fi
  printf '%s\n' "$lines"
}
