# shellcheck shell=bash
# shellcheck disable=SC2034  # NETZ_* lesen die einbindenden Skripte
# Netzgrenze (Spec 064): Von außen nur noch das Tailnet. UFW lässt eingehend nur tailscale0, den direkten
# WireGuard-Port von Tailscale und Loopback zu; SSH aus dem öffentlichen Netz ist zu. Ein sshd-Drop-in verbietet
# Root-Login und Passwörter. Rückweg aus einer Sicherung, Totmannschalter über systemd-run.
# Von pocket-netzgrenze, setup-host.sh, pocket-status und den Tests eingebunden. Braucht log und warn.
#
# Schalter in pocket-concierge.env:
#   POCKET_CONCIERGE_NETZGRENZE=0|1   setup-host.sh schaltet die Netzgrenze ein (1) oder lässt sie, wie sie ist (0,
#                                     Standard). Ausschalten nur bewusst: sudo pocket-netzgrenze aus.
#
# Für Tests umlenkbar: POCKET_NETZGRENZE_DIR, POCKET_SSHD_CONFIG_DIR, POCKET_UFW_ETC, POCKET_UFW_DEFAULT, POCKET_UFW,
# POCKET_SSHD, POCKET_TAILSCALE, POCKET_SYSTEMCTL, POCKET_SYSTEMD_RUN, POCKET_IP, POCKET_SS.

netzgrenze_settings() {
  NETZGRENZE="${POCKET_CONCIERGE_NETZGRENZE:-0}"
  [[ $NETZGRENZE == 1 ]] || NETZGRENZE=0
  NETZ_DIR="${POCKET_NETZGRENZE_DIR:-/var/lib/pocket-concierge/netzgrenze}"
  NETZ_BACKUP="$NETZ_DIR/backup"
  NETZ_ACTIVE="$NETZ_DIR/active"
  NETZ_PROBE="$NETZ_DIR/probe"
  NETZ_LAST="$NETZ_DIR/letzter-rueckweg"
  NETZ_DROPIN="${POCKET_SSHD_CONFIG_DIR:-/etc/ssh/sshd_config.d}/00-pocket-netzgrenze.conf"
  NETZ_UFW_ETC="${POCKET_UFW_ETC:-/etc/ufw}"
  NETZ_UFW_DEFAULT="${POCKET_UFW_DEFAULT:-/etc/default/ufw}"
  NETZ_UFW="${POCKET_UFW:-ufw}"
  NETZ_SSHD="${POCKET_SSHD:-/usr/sbin/sshd}"
  NETZ_TS="${POCKET_TAILSCALE:-tailscale}"
  NETZ_SYSTEMCTL="${POCKET_SYSTEMCTL:-systemctl}"
  NETZ_SYSTEMD_RUN="${POCKET_SYSTEMD_RUN:-systemd-run}"
  NETZ_IP="${POCKET_IP:-ip}"
  NETZ_SS="${POCKET_SS:-ss}"
  NETZ_TS_IF="${POCKET_NETZGRENZE_TS_IF:-tailscale0}"
  NETZ_TS_PORT="${POCKET_NETZGRENZE_TS_PORT:-41641}"
  NETZ_SSH_UNIT="${POCKET_SSH_UNIT:-ssh.service}"
  NETZ_PROBE_UNIT=pocket-netzgrenze-probe
  NETZ_COMMENT=pocket-netzgrenze
}

# Inhalt des sshd-Drop-ins. sshd nimmt bei jeder Einstellung den ERSTEN Wert; 00- wird vor 50-cloud-init.conf
# gelesen (Include in alphabetischer Reihenfolge am Anfang von sshd_config). Geprüft wird das mit sshd -T.
netzgrenze_dropin_content() {
  cat <<'EOF'
# Von Pocket Concierge verwaltet (Netzgrenze, Spec 064). Rückweg: sudo pocket-netzgrenze aus
# Tailscale SSH (tailscaled) ist davon unabhängig.
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
}

# ---------- Vorbedingungen ----------

# Liegt <adresse> im Tailnet (100.64.0.0/10 oder fd7a:115c:a1e0::/48) oder auf Loopback?
netzgrenze_tailnet_addr() {
  local a="${1#[}" o2
  a="${a%]}"
  case $a in
    127.*|::1|::ffff:127.*) return 0 ;;
    fd7a:115c:a1e0:*) return 0 ;;
    100.*) o2="${a#100.}"; o2="${o2%%.*}"; [[ $o2 =~ ^[0-9]+$ ]] && ((o2 >= 64 && o2 <= 127)) ;;
    *) return 1 ;;
  esac
}

# Probleme, die ein Einschalten verhindern, eine Zeile je Problem (leer = in Ordnung).
netzgrenze_problems() {
  local link state
  command -v "$NETZ_UFW" >/dev/null 2>&1 || echo "ufw fehlt (sudo apt-get install ufw)"
  link="$("$NETZ_IP" -o link show "$NETZ_TS_IF" 2>/dev/null || true)"
  if [[ -z $link ]]; then
    echo "Schnittstelle $NETZ_TS_IF fehlt (Tailscale nicht eingerichtet?)"
  elif [[ ! $link =~ \<([A-Z_,]*,)?UP(,[A-Z_,]*)?\> ]]; then
    echo "Schnittstelle $NETZ_TS_IF ist nicht UP"
  fi
  state="$("$NETZ_TS" status --json 2>/dev/null | jq -r '.BackendState // empty' 2>/dev/null || true)"
  [[ $state == Running ]] || echo "Tailscale nicht verbunden (BackendState: ${state:-unbekannt}; tailscale status)"
  [[ -n $("$NETZ_TS" ip -4 2>/dev/null | head -1) ]] || echo "Tailscale hat keine IPv4-Adresse (tailscale ip -4)"
}

# Hinweise, die nicht blockieren (Tailscale SSH aus, Funnel ohne tailscaled …), eine Zeile je Hinweis.
netzgrenze_hints() {
  local prefs
  prefs="$("$NETZ_TS" debug prefs 2>/dev/null || true)"
  if [[ -n $prefs ]] && ! jq -e '.RunSSH == true' >/dev/null 2>&1 <<<"$prefs"; then
    echo "Tailscale SSH ist aus: Zugang dann nur per OpenSSH über die Tailnet-Adresse mit Schlüssel"
  fi
}

# SSH-Verbindungen, die über eine öffentliche Adresse dieses Servers laufen (lokale Adresse nicht im Tailnet).
# Ausgabe: je Verbindung "lokal gegenstelle".
netzgrenze_public_ssh() {
  local local_addr peer
  while read -r local_addr peer; do
    [[ -n $local_addr ]] || continue
    netzgrenze_tailnet_addr "${local_addr%:*}" || printf '%s %s\n' "$local_addr" "$peer"
  done < <("$NETZ_SS" -tnH state established '( sport = :22 )' 2>/dev/null | awk '{print $(NF-1), $NF}')
}

# ---------- Zustand ----------

netzgrenze_ufw_enabled() {
  local out
  if [[ $EUID -eq 0 ]] && command -v "$NETZ_UFW" >/dev/null 2>&1; then
    out="$("$NETZ_UFW" status 2>/dev/null || true)"
    [[ $out == "Status: active"* ]]
  else
    grep -qx 'ENABLED=yes' "$NETZ_UFW_ETC/ufw.conf" 2>/dev/null
  fi
}

# Wirksame sshd-Werte (nur root): Drop-in greift, wenn alle drei Werte "no" sind.
netzgrenze_sshd_effective_ok() {
  local eff
  eff="$("$NETZ_SSHD" -T 2>/dev/null)" || return 1
  grep -qx 'permitrootlogin no' <<<"$eff" &&
    grep -qx 'passwordauthentication no' <<<"$eff" &&
    grep -qx 'kbdinteractiveauthentication no' <<<"$eff"
}

netzgrenze_probe_deadline() {
  local d
  d="$(cat "$NETZ_PROBE" 2>/dev/null)"
  [[ $d =~ ^[0-9]+$ ]] && "$NETZ_SYSTEMCTL" is-active --quiet "$NETZ_PROBE_UNIT.timer" 2>/dev/null && printf '%s\n' "$d"
}

# Eine Zeile für pocket-status (ohne root lesbar).
netzgrenze_status_line() {
  local d missing=()
  if [[ -e $NETZ_ACTIVE ]]; then
    grep -qx 'ENABLED=yes' "$NETZ_UFW_ETC/ufw.conf" 2>/dev/null || missing+=("UFW nicht aktiv")
    [[ -e $NETZ_DROPIN ]] || missing+=("sshd-Drop-in fehlt")
    if ((${#missing[@]})); then
      local joined
      joined="$(printf '%s, ' "${missing[@]}")"
      printf 'Netzgrenze: unvollständig (%s; sudo pocket-netzgrenze status)\n' "${joined%, }"
      return
    fi
    if d="$(netzgrenze_probe_deadline)"; then
      printf 'Netzgrenze: an, PROBEZEIT bis %s, dann automatisch zurück (behalten: sudo pocket-netzgrenze bestaetigen)\n' "$(date -d "@$d" '+%H:%M:%S')"
    else
      printf 'Netzgrenze: an (UFW: nur Tailnet und Tailscale-UDP; sshd ohne Root-Login und Passwort)\n'
    fi
  elif [[ -r $NETZ_LAST ]] && [[ $(sed -n 's/^grund=//p' "$NETZ_LAST") == totmann ]]; then
    printf 'Netzgrenze: aus (vom Totmannschalter zurückgenommen am %s; sudo pocket-netzgrenze status)\n' "$(sed -n 's/^ts=//p' "$NETZ_LAST")"
  else
    printf 'Netzgrenze: aus (Vorschau: pocket-netzgrenze plan)\n'
  fi
}

# ---------- Sicherung, Einschalten, Rückweg ----------

# Sicherung des Zustands vor dem ersten Einschalten (bleibt bei weiteren Läufen das Original).
netzgrenze_backup() {
  local f
  [[ -d $NETZ_BACKUP ]] && return 0
  install -d -m 0755 "$NETZ_DIR"
  install -d -m 0700 "$NETZ_BACKUP.tmp"
  if netzgrenze_ufw_enabled; then echo yes; else echo no; fi > "$NETZ_BACKUP.tmp/ufw-active"
  for f in ufw.conf user.rules user6.rules; do
    [[ -e $NETZ_UFW_ETC/$f ]] && cp -p "$NETZ_UFW_ETC/$f" "$NETZ_BACKUP.tmp/$f"
  done
  [[ -e $NETZ_UFW_DEFAULT ]] && cp -p "$NETZ_UFW_DEFAULT" "$NETZ_BACKUP.tmp/default-ufw"
  [[ -e $NETZ_DROPIN ]] && cp -p "$NETZ_DROPIN" "$NETZ_BACKUP.tmp/sshd-dropin"
  printf 'ts=%s\n' "$(date -u +%FT%TZ)" > "$NETZ_BACKUP.tmp/info"
  mv "$NETZ_BACKUP.tmp" "$NETZ_BACKUP"
  log "Netzgrenze: Sicherung in $NETZ_BACKUP"
}

netzgrenze_sshd_reload() {
  if "$NETZ_SSHD" -t >/dev/null 2>&1; then
    "$NETZ_SYSTEMCTL" try-reload-or-restart "$NETZ_SSH_UNIT" >/dev/null 2>&1 || warn "Netzgrenze: $NETZ_SSH_UNIT nicht neu geladen"
  else
    warn "Netzgrenze: sshd -t schlägt fehl, $NETZ_SSH_UNIT NICHT neu geladen (bestehende Sitzungen bleiben)"
    return 1
  fi
}

# Schaltet ein. Bei einem Fehler unterwegs: vollständiger Rückweg, Rückgabe 1.
netzgrenze_apply() {
  local tmp rule
  netzgrenze_backup || { warn "Netzgrenze: Sicherung fehlgeschlagen, nichts geändert"; return 1; }
  # 1. sshd-Drop-in: erst prüfen, dann übernehmen
  tmp="$NETZ_DROPIN.pocket-tmp"
  install -d -m 0755 "$(dirname "$NETZ_DROPIN")"
  (umask 022; netzgrenze_dropin_content > "$tmp") || { rm -f "$tmp"; return 1; }
  mv -f "$tmp" "$NETZ_DROPIN"
  if ! "$NETZ_SSHD" -t >/dev/null 2>&1; then
    warn "Netzgrenze: sshd -t schlägt mit dem Drop-in fehl, Rückweg"
    netzgrenze_revert manuell; return 1
  fi
  if ! netzgrenze_sshd_effective_ok; then
    warn "Netzgrenze: sshd -T zeigt nicht PermitRootLogin/PasswordAuthentication/KbdInteractiveAuthentication no (greift eine frühere Datei oder fehlt das Include?), Rückweg"
    netzgrenze_revert manuell; return 1
  fi
  # 2. UFW
  if ! { "$NETZ_UFW" default deny incoming >/dev/null &&
         "$NETZ_UFW" default allow outgoing >/dev/null &&
         "$NETZ_UFW" allow in on "$NETZ_TS_IF" comment "$NETZ_COMMENT" >/dev/null &&
         "$NETZ_UFW" allow "$NETZ_TS_PORT/udp" comment "$NETZ_COMMENT tailscale direkt" >/dev/null; }; then
    warn "Netzgrenze: UFW-Regeln nicht gesetzt, Rückweg"
    netzgrenze_revert manuell; return 1
  fi
  for rule in 22/tcp 22 OpenSSH; do
    "$NETZ_UFW" delete allow "$rule" >/dev/null 2>&1 || true
  done
  if ! "$NETZ_UFW" --force enable >/dev/null; then
    warn "Netzgrenze: ufw enable fehlgeschlagen, Rückweg"
    netzgrenze_revert manuell; return 1
  fi
  "$NETZ_UFW" status 2>/dev/null | grep -E '(^|[^0-9])22(/tcp)?([^0-9]|$)' | grep -v "on $NETZ_TS_IF" | while IFS= read -r rule; do
    warn "Netzgrenze: ältere UFW-Regel lässt Port 22 weiter zu: $rule (prüfen: sudo ufw status numbered)"
  done
  # 3. sshd neu laden (bestehende Sitzungen bleiben)
  netzgrenze_sshd_reload || true
  printf 'since=%s\n' "$(date -u +%FT%TZ)" > "$NETZ_ACTIVE.tmp"
  if [[ -e $NETZ_ACTIVE ]]; then rm -f "$NETZ_ACTIVE.tmp"; else mv "$NETZ_ACTIVE.tmp" "$NETZ_ACTIVE"; fi
  rm -f "$NETZ_LAST"
  log "Netzgrenze an: eingehend nur $NETZ_TS_IF und $NETZ_TS_PORT/udp, sshd ohne Root-Login und Passwort"
}

# Rückweg aus der Sicherung: UFW wie vorher (Dateien zurück, vorher aus → disable), Drop-in wie vorher, sshd neu.
# <grund>: manuell | totmann
netzgrenze_revert() {
  local grund="${1:-manuell}" f was
  if [[ ! -d $NETZ_BACKUP ]]; then
    if [[ -e $NETZ_ACTIVE ]]; then
      warn "Netzgrenze: keine Sicherung gefunden; nur Drop-in entfernt, UFW unverändert (sudo ufw status verbose)"
      rm -f "$NETZ_DROPIN" "$NETZ_ACTIVE"
      netzgrenze_sshd_reload || true
    else
      log "Netzgrenze: nichts zurückzunehmen"
    fi
    return 0
  fi
  was="$(cat "$NETZ_BACKUP/ufw-active" 2>/dev/null)"
  if [[ $was != yes ]]; then
    "$NETZ_UFW" --force disable >/dev/null 2>&1 || warn "Netzgrenze: ufw disable fehlgeschlagen"
  fi
  for f in ufw.conf user.rules user6.rules; do
    [[ -e $NETZ_BACKUP/$f ]] && cp -p "$NETZ_BACKUP/$f" "$NETZ_UFW_ETC/$f"
  done
  [[ -e $NETZ_BACKUP/default-ufw ]] && cp -p "$NETZ_BACKUP/default-ufw" "$NETZ_UFW_DEFAULT"
  if [[ $was == yes ]]; then
    "$NETZ_UFW" reload >/dev/null 2>&1 || warn "Netzgrenze: ufw reload fehlgeschlagen (sudo ufw status verbose)"
  fi
  if [[ -e $NETZ_BACKUP/sshd-dropin ]]; then cp -p "$NETZ_BACKUP/sshd-dropin" "$NETZ_DROPIN"; else rm -f "$NETZ_DROPIN"; fi
  netzgrenze_sshd_reload || true
  if [[ $grund != totmann ]]; then
    "$NETZ_SYSTEMCTL" stop "$NETZ_PROBE_UNIT.timer" >/dev/null 2>&1 || true
  fi
  rm -f "$NETZ_PROBE" "$NETZ_ACTIVE"
  mv "$NETZ_BACKUP" "$NETZ_BACKUP.$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
  printf 'grund=%s\nts=%s\n' "$grund" "$(date '+%F %T')" > "$NETZ_LAST"
  log "Netzgrenze aus (Grund: $grund): UFW wie vorher ($( [[ $was == yes ]] && echo aktiv || echo inaktiv)), sshd-Drop-in zurückgenommen"
}

# Totmannschalter: in <sekunden> läuft "<befehl> aus --totmann", wenn niemand bestaetigen aufruft.
netzgrenze_probe_start() {
  local secs="$1" self="$2"
  "$NETZ_SYSTEMCTL" stop "$NETZ_PROBE_UNIT.timer" >/dev/null 2>&1 || true
  "$NETZ_SYSTEMCTL" reset-failed "$NETZ_PROBE_UNIT.service" "$NETZ_PROBE_UNIT.timer" >/dev/null 2>&1 || true
  "$NETZ_SYSTEMD_RUN" --quiet --unit="$NETZ_PROBE_UNIT" --on-active="${secs}s" --timer-property=AccuracySec=1s \
    --description="Pocket Concierge: Netzgrenze zurücknehmen, wenn nicht bestätigt (Spec 064)" \
    "$self" aus --totmann >/dev/null || return 1
  echo $(( $(date +%s) + secs )) > "$NETZ_PROBE"
}

netzgrenze_probe_stop() {
  "$NETZ_SYSTEMCTL" stop "$NETZ_PROBE_UNIT.timer" >/dev/null 2>&1 || true
  rm -f "$NETZ_PROBE"
}
