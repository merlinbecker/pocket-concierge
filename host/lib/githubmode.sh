# shellcheck shell=bash
# GitHub über den Broker (Spec 022): Umschalten der Agenten-Kennung zwischen „direkt“ (PAT in gh) und „broker“.
# Von pocket-github-mode (root), pocket-status und den Tests eingebunden. Braucht log und warn.
#
#   direkt  gh mit eigener Anmeldung (hosts.yml), git über den Credential-Helper von gh. Stand vor Spec 022.
#   broker  gh über /run/pocket-broker/gh.sock (http_unix_socket) mit Platzhalter statt Token, git über
#           url.<gateway>.insteadOf, kein Credential-Helper für github.com. Das Token liegt nur im Broker.
#
# Alle Rollen teilen ein Home (A8), also gilt der Modus für alle Rollen. „broker“ nur nach grüner Probe
# (pocket-github probe, höchstens 24 h alt). Vorher wird die alte Anmeldung root-eigen gesichert (0600);
# „direkt“ stellt sie wieder her, bis die Rotation bestätigt ist (dann wird die Sicherung gelöscht).
# Beliebig oft ausführbar (idempotent). pocket-update ändert den Modus nie.

github_mode_settings() {
  GHM_USER="${POCKET_GITHUB_AGENT_USER:-${POCKET_CONCIERGE_USER:-}}"
  GHM_HOME="${POCKET_GITHUB_AGENT_HOME:-}"
  if [[ -z $GHM_HOME && -n $GHM_USER ]]; then
    GHM_HOME="$(getent passwd "$GHM_USER" | cut -d: -f6)"
  fi
  GHM_STATE_DIR="${POCKET_GITHUB_STATE_DIR:-/var/lib/pocket-concierge}"
  GHM_BACKUP="$GHM_STATE_DIR/github-direkt.bak"
  GHM_MARK="$GHM_STATE_DIR/github-mode"
  GHM_STATUS="${POCKET_BROKER_STATUS:-${BROKER_RUN:-/run/pocket-broker}/status.json}"
  GHM_SOCKET="${POCKET_GITHUB_SOCKET:-/run/pocket-broker/gh.sock}"
  GHM_PORT="${POCKET_GITHUB_GIT_PORT:-}"
  if [[ -z $GHM_PORT && -r ${BROKER_ENV:-/etc/pocket-concierge/broker.env} ]]; then
    GHM_PORT="$(sed -n 's/^PKB_GIT_PORT=//p' "${BROKER_ENV:-/etc/pocket-concierge/broker.env}" | tail -1)"
  fi
  GHM_PORT="${GHM_PORT:-7380}"
  GHM_GATEWAY="http://127.0.0.1:$GHM_PORT/"
  GHM_PROBE_MAX_AGE="${POCKET_GITHUB_PROBE_MAX_AGE:-86400}"
  GHM_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
}

# Befehl als Agenten-Kennung (root: runuser; Tests ohne root: direkt mit HOME).
ghm_as_agent() {
  if [[ $EUID -eq 0 && $(id -un) != "$GHM_USER" ]]; then
    runuser -u "$GHM_USER" -- env HOME="$GHM_HOME" "$@"
  else
    env HOME="$GHM_HOME" "$@"
  fi
}

ghm_git() { ghm_as_agent git config --global "$@"; }

# Datei als Agenten-Kennung schreiben (Inhalt von stdin), Modus 0600.
ghm_write() {
  local dest="$1" tmp
  tmp="$(mktemp "$dest.XXXXXX")"
  cat > "$tmp"
  chmod 0600 "$tmp"
  [[ $EUID -ne 0 ]] || chown "$GHM_USER:" "$tmp"
  mv -f "$tmp" "$dest"
}

# direkt | broker | gemischt (nach Dateien, nicht nach der Markierung)
github_mode_current() {
  local hosts="$GHM_HOME/.config/gh/hosts.yml" cfg="$GHM_HOME/.config/gh/config.yml" n=0
  grep -qsE '^\s*oauth_token:\s*pocket-broker\s*$' "$hosts" && n=$((n + 1))
  grep -qsE '^http_unix_socket:\s*\S' "$cfg" && n=$((n + 1))
  ghm_git --get-all "url.$GHM_GATEWAY.insteadof" >/dev/null 2>&1 && n=$((n + 1))
  case $n in
    0) echo direkt ;;
    3) echo broker ;;
    *) echo gemischt ;;
  esac
}

# Prüft die Vorbedingungen für „broker“ aus der Statusdatei des Brokers. Ausgabe: Grund, Exit 1 bei Problem.
github_mode_ready() {
  local now age
  [[ -r $GHM_STATUS ]] || { echo "Broker-Status fehlt ($GHM_STATUS): läuft pocket-broker?"; return 1; }
  jq -e '.github.enabled' "$GHM_STATUS" >/dev/null 2>&1 || { echo "GitHub im Broker abgeschaltet"; return 1; }
  jq -e '.github.token' "$GHM_STATUS" >/dev/null 2>&1 || { echo "kein PAT im Broker (/broker/, Bereich GitHub)"; return 1; }
  jq -e '.vault == "ready" and (.locked | not)' "$GHM_STATUS" >/dev/null 2>&1 ||
    { echo "Tresor nicht entsperrt oder Sperre aktiv"; return 1; }
  jq -e '.github.repos >= 1' "$GHM_STATUS" >/dev/null 2>&1 || { echo "keine bestätigten Repos"; return 1; }
  jq -e '.github.probe.ok == true' "$GHM_STATUS" >/dev/null 2>&1 ||
    { echo "Probe nicht grün (als Rolle: pocket-github probe)"; return 1; }
  now="$(date +%s)"
  age=$((now - $(jq -r '.github.probe.at // 0' "$GHM_STATUS")))
  ((age <= GHM_PROBE_MAX_AGE)) || { echo "Probe älter als $((GHM_PROBE_MAX_AGE / 3600)) h, bitte wiederholen"; return 1; }
}

# Sicherung der alten Anmeldung (nur einmal; eine vorhandene Sicherung wird nie überschrieben).
github_mode_backup() {
  local tmp f
  [[ -e $GHM_BACKUP ]] && return 0
  tmp="$(mktemp -d)"
  for f in .config/gh/hosts.yml .config/gh/config.yml .git-credentials; do
    if [[ -f $GHM_HOME/$f ]]; then
      mkdir -p "$tmp/home/$(dirname "$f")"
      cp -p "$GHM_HOME/$f" "$tmp/home/$f"
    fi
  done
  ghm_git --get-regexp '^credential\.' > "$tmp/credential.txt" 2>/dev/null || true
  install -d -m 0700 "$GHM_STATE_DIR"
  (umask 077; tar -C "$tmp" -czf "$GHM_BACKUP.tmp" .)
  chmod 0600 "$GHM_BACKUP.tmp"
  mv -f "$GHM_BACKUP.tmp" "$GHM_BACKUP"
  rm -rf "$tmp"
  log "Alte Anmeldung gesichert: $GHM_BACKUP (root, 0600, bis zur Rotation)"
}

ghm_set_socket() {
  local cfg="$GHM_HOME/.config/gh/config.yml" value="$1"
  ghm_as_agent mkdir -p "$GHM_HOME/.config/gh"
  {
    [[ -f $cfg ]] && grep -v '^http_unix_socket:' "$cfg"
    [[ -n $value ]] && printf 'http_unix_socket: %s\n' "$value"
  } > "$cfg.new.$$" || true
  ghm_write "$cfg" < "$cfg.new.$$"
  rm -f "$cfg.new.$$"
}

ghm_drop_github_credentials() {
  local f="$GHM_HOME/.git-credentials"
  [[ -f $f ]] || return 0
  grep -v 'github\.com' "$f" > "$f.new.$$" || true
  ghm_write "$f" < "$f.new.$$"
  rm -f "$f.new.$$"
  [[ -s $f ]] || rm -f "$f"
}

github_mode_broker() {
  local why user
  if ! why="$(github_mode_ready)"; then
    warn "Umstellung abgebrochen, nichts geändert: $why"
    return 1
  fi
  github_mode_backup
  user="$(sed -n 's/^\s*user:\s*//p' "$GHM_HOME/.config/gh/hosts.yml" 2>/dev/null | head -1 | tr -cd 'A-Za-z0-9-')"
  ghm_as_agent mkdir -p "$GHM_HOME/.config/gh"
  user="${user:-pocket}"
  printf 'github.com:\n    users:\n        %s:\n            oauth_token: pocket-broker\n    git_protocol: https\n    oauth_token: pocket-broker\n    user: %s\n' "$user" "$user" \
    | ghm_write "$GHM_HOME/.config/gh/hosts.yml"
  ghm_set_socket "$GHM_SOCKET"
  ghm_git --remove-section credential.https://github.com >/dev/null 2>&1 || true
  ghm_git --remove-section credential.https://gist.github.com >/dev/null 2>&1 || true
  ghm_drop_github_credentials
  ghm_git --unset-all "url.$GHM_GATEWAY.insteadof" >/dev/null 2>&1 || true
  ghm_git --add "url.$GHM_GATEWAY.insteadOf" https://github.com/
  ghm_git --add "url.$GHM_GATEWAY.insteadOf" git@github.com:
  ghm_git --add "url.$GHM_GATEWAY.insteadOf" ssh://git@github.com/
  install -d -m 0755 "$GHM_STATE_DIR"
  echo broker > "$GHM_MARK"
  log "Modus broker: gh über $GHM_SOCKET, git über $GHM_GATEWAY, kein Token im Home der Agenten-Kennung"
  if ! github_mode_inventory_clean; then
    warn "Inventur findet noch Token-Spuren (pocket-github inventur); bitte von Hand entfernen"
  fi
}

github_mode_direkt() {
  local tmp line key value
  if [[ $(github_mode_current) == direkt ]]; then
    log "Modus ist schon direkt, nichts geändert"
    install -d -m 0755 "$GHM_STATE_DIR"
    echo direkt > "$GHM_MARK"
    return 0
  fi
  ghm_git --remove-section "url.$GHM_GATEWAY" >/dev/null 2>&1 || true
  ghm_set_socket ""
  if [[ -r $GHM_BACKUP ]]; then
    tmp="$(mktemp -d)"
    tar -C "$tmp" -xzf "$GHM_BACKUP"
    if [[ -f $tmp/home/.config/gh/hosts.yml ]]; then
      ghm_write "$GHM_HOME/.config/gh/hosts.yml" < "$tmp/home/.config/gh/hosts.yml"
    fi
    if [[ -f $tmp/home/.config/gh/config.yml ]]; then
      ghm_write "$GHM_HOME/.config/gh/config.yml" < "$tmp/home/.config/gh/config.yml"
    fi
    if [[ -f $tmp/home/.git-credentials ]]; then
      ghm_write "$GHM_HOME/.git-credentials" < "$tmp/home/.git-credentials"
    fi
    ghm_git --remove-section credential.https://github.com >/dev/null 2>&1 || true
    ghm_git --remove-section credential.https://gist.github.com >/dev/null 2>&1 || true
    while IFS= read -r line; do
      key="${line%% *}"
      value="${line#"$key"}"
      value="${value# }"
      [[ $key == credential.* ]] || continue
      ghm_git --add "$key" "$value"
    done < "$tmp/credential.txt"
    rm -rf "$tmp"
    log "Modus direkt: alte Anmeldung aus der Sicherung wiederhergestellt"
  else
    # nur den Platzhalter entfernen, nie eine echte Anmeldung
    if grep -qsE '^\s*oauth_token:\s*pocket-broker\s*$' "$GHM_HOME/.config/gh/hosts.yml"; then
      rm -f "$GHM_HOME/.config/gh/hosts.yml"
    fi
    warn "Keine Sicherung (Rotation schon bestätigt). Als $GHM_USER neu anmelden: gh auth login && gh auth setup-git"
  fi
  install -d -m 0755 "$GHM_STATE_DIR"
  echo direkt > "$GHM_MARK"
}

github_mode_confirm_rotation() {
  local rot
  rot="$(jq -r '.github.rotation // ""' "$GHM_STATUS" 2>/dev/null)"
  if [[ $rot != erledigt ]]; then
    warn "Rotation nicht bestätigt (Broker: ${rot:-unbekannt}). Erst neues PAT auf /broker/ eintragen, altes bei GitHub widerrufen und dort bestätigen."
    return 1
  fi
  if [[ -e $GHM_BACKUP ]]; then
    shred -u "$GHM_BACKUP" 2>/dev/null || rm -f "$GHM_BACKUP"
    log "Sicherung der alten Anmeldung gelöscht (sie enthielt das widerrufene PAT)"
  fi
}

# 0 = keine Token-Spuren im Home der Agenten-Kennung
github_mode_inventory_clean() {
  python3 -I "$GHM_LIB/pocket_github.py" inventur --home "$GHM_HOME" --json >/dev/null 2>&1
}

github_mode_status() {
  local mode mark probe
  mode="$(github_mode_current)"
  mark="$(cat "$GHM_MARK" 2>/dev/null || echo direkt)"
  printf 'Modus:      %s%s\n' "$mode" "$([[ $mode != "$mark" ]] && printf ' (zuletzt geschaltet: %s)' "$mark")"
  printf 'Sicherung:  %s\n' "$([[ -e $GHM_BACKUP ]] && echo "vorhanden ($GHM_BACKUP)" || echo keine)"
  if [[ -r $GHM_STATUS ]]; then
    probe="$(jq -r '.github.probe | if .at then (if .ok then "grün" else "rot" end) + " " + (.at | strftime("%Y-%m-%d %H:%M")) else "noch nicht" end' "$GHM_STATUS" 2>/dev/null)"
    printf 'Broker:     PAT %s, Repos %s, Probe %s, Rotation %s\n' \
      "$(jq -r 'if .github.token then "ja" else "nein" end' "$GHM_STATUS")" \
      "$(jq -r '.github.repos' "$GHM_STATUS")" "$probe" "$(jq -r '.github.rotation // "-"' "$GHM_STATUS")"
  else
    printf 'Broker:     Status nicht lesbar\n'
  fi
  if github_mode_inventory_clean; then
    printf 'Inventur:   keine Token-Spuren im Home der Agenten-Kennung\n'
  else
    printf 'Inventur:   Token-Spuren gefunden (pocket-github inventur --home %s)\n' "$GHM_HOME"
  fi
}

# Eine Zeile für pocket-status
github_status_line() {
  local mode token probe rot
  mode="$(cat "$GHM_MARK" 2>/dev/null || echo direkt)"
  if [[ -r $GHM_STATUS ]] && jq -e '.github' "$GHM_STATUS" >/dev/null 2>&1; then
    token="$(jq -r 'if .github.token then "PAT im Broker" else "kein PAT im Broker" end' "$GHM_STATUS")"
    probe="$(jq -r '.github.probe | if .at then "Probe " + (if .ok then "grün" else "rot" end) else "Probe –" end' "$GHM_STATUS")"
    rot="$(jq -r '.github.rotation // ""' "$GHM_STATUS")"
    printf 'GitHub:  Modus %s, %s, %s, offene Freigaben %s%s\n' "$mode" "$token" "$probe" \
      "$(jq -r '.github.open_requests' "$GHM_STATUS")" \
      "$([[ $mode == broker && $rot != erledigt ]] && printf ', ROTATION offen (neues PAT, altes widerrufen)')"
  else
    printf 'GitHub:  Modus %s\n' "$mode"
  fi
}
