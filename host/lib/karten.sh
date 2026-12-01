# Kartenverteiler (Spec 023): Ein/Aus für setup-host.sh, Übergabe von pocket-frame-push, Statuszeilen.
# Erwartet: log, warn; REPO_DIR. Schalter aus pocket-concierge.env:
#   POCKET_CONCIERGE_KARTEN          1 (Standard) = Dienst an, 0 = aus
#   POCKET_CONCIERGE_KARTEN_PICPAK   schatten (Standard) = rendern ohne Upload, upload = hochladen,
#                                    pull = der Rahmen holt sein Bild selbst ab (Spec 039, kein Upload);
#                                    bei upload und pull schaltet karten_apply pocket-frame-push ab
# Die Weiche der Geräte (PDC_KARTEN_MODE=parallel|karten) steht in server.env; umschalten nur durch den Nutzer.
# shellcheck shell=bash

KARTEN_UNIT=pocket-karten.service

# karten_apply: Unit ein- oder ausschalten (idempotent), danach PicPak-Übergabe
karten_apply() {
  if [[ ${POCKET_CONCIERGE_KARTEN:-1} == 0 ]]; then
    systemctl disable --now "$KARTEN_UNIT" >/dev/null 2>&1 || true
    log "Kartenverteiler: aus (POCKET_CONCIERGE_KARTEN=0)"
    return 0
  fi
  if [[ ! -x $REPO_DIR/server/.venv/bin/python ]]; then
    warn "Kartenverteiler: Python-Umgebung des Servers fehlt ($REPO_DIR/server/.venv), Dienst nicht gestartet"
    return 1
  fi
  systemctl enable "$KARTEN_UNIT" >/dev/null 2>&1 || { warn "Kartenverteiler: enable gescheitert"; return 1; }
  systemctl restart "$KARTEN_UNIT" || { warn "Kartenverteiler: Start gescheitert (journalctl -u $KARTEN_UNIT)"; return 1; }
  local mode
  mode="$(karten_picpak_mode)"
  if [[ $mode == upload ]]; then
    systemctl disable --now pocket-frame-push.service >/dev/null 2>&1 || true
    log "Kartenverteiler: an, PicPak-Upload durch den Kartenverteiler (dienst:pocket-karten), pocket-frame-push aus"
  elif [[ $mode == pull ]]; then
    systemctl disable --now pocket-frame-push.service >/dev/null 2>&1 || true
    log "Kartenverteiler: an, PicPak holt sein Bild selbst ab (/geraet/v1/picpak/bild), kein Upload, pocket-frame-push aus"
  else
    log "Kartenverteiler: an, PicPak im Schatten (kein Upload; pocket-frame-push bleibt zuständig)"
  fi
}

# karten_picpak_mode: schatten | upload | pull (Unbekanntes gilt als schatten)
karten_picpak_mode() {
  case ${POCKET_CONCIERGE_KARTEN_PICPAK:-schatten} in
    upload) echo upload ;;
    pull) echo pull ;;
    *) echo schatten ;;
  esac
}

# karten_frame_push_wanted: 0, wenn pocket-frame-push laufen soll (nicht vom Kartenverteiler übernommen)
karten_frame_push_wanted() {
  [[ ${POCKET_CONCIERGE_KARTEN:-1} == 0 || $(karten_picpak_mode) == schatten ]]
}

# karten_status <repo> <python-aufruf…>: Zeilen für pocket-status
karten_status() {
  local repo="$1"; shift
  local state
  state="$(systemctl is-active "$KARTEN_UNIT" 2>/dev/null)"
  [[ ${POCKET_CONCIERGE_KARTEN:-1} == 0 && $state != active ]] && return 0
  printf 'Kartenverteiler: Dienst %s, PicPak %s\n' "${state:-unbekannt}" "$(karten_picpak_mode)"
  (cd "$repo/karten" && "$@" -m pocket_karten.cli status 2>/dev/null | sed -n '2,$p')
}
