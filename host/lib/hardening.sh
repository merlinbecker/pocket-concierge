# shellcheck shell=bash
# shellcheck disable=SC2034  # HARDENING_* und FRONTDOOR_RUN_USER lesen die einbindenden Skripte
# Härtung H1 (Spec 016): Agenten-Kennung ohne allgemeines sudo, eigene Admin-Kennung für den Menschen,
# sudoers-Allowlist, root-Helfer für privilegierte Aktionen. Von setup-host.sh, pocket-hardening,
# pocket-update, pocket-status und den Tests eingebunden. Braucht log und warn sowie CONF_DIR.
#
# Schalter in pocket-concierge.env:
#   POCKET_CONCIERGE_HARDENING=0|1         H1 aus (Standard) oder an
#   POCKET_CONCIERGE_ADMIN_USER=<name>     Admin-Kennung des Menschen (Pflicht für H1)
#   POCKET_CONCIERGE_ADMIN_KEYS_FILE=…     öffentliche SSH-Schlüssel für die Admin-Kennung (optional)
#
# Für Tests umlenkbar: POCKET_SUDOERS_DIR, POCKET_HARDENING_DIR, POCKET_VISUDO, POCKET_SUDO, POCKET_BIN_DIR,
# POCKET_BROKER_STATUS.

HARDENING_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

hardening_settings() {
  HARDENING="${POCKET_CONCIERGE_HARDENING:-0}"
  [[ $HARDENING == 1 ]] || HARDENING=0
  AGENT_USER="${POCKET_CONCIERGE_USER:-}"
  ADMIN_USER="${POCKET_CONCIERGE_ADMIN_USER:-}"
  ADMIN_KEYS_FILE="${POCKET_CONCIERGE_ADMIN_KEYS_FILE:-}"
  HARDENING_DIR="${POCKET_HARDENING_DIR:-${CONF_DIR:-/etc/pocket-concierge}/hardening}"
  SUDOERS_DIR="${POCKET_SUDOERS_DIR:-/etc/sudoers.d}"
  AGENT_SUDOERS="$SUDOERS_DIR/60-pocket-agent"
  ADMIN_SUDOERS="$SUDOERS_DIR/50-pocket-admin"
  VISUDO="${POCKET_VISUDO:-visudo}"
  SUDO_BIN="${POCKET_SUDO:-sudo}"
  TOOL_DIR="${POCKET_BIN_DIR:-/usr/local/bin}"
  HARDENING_BROKER_STATUS="${POCKET_BROKER_STATUS:-/run/pocket-broker/status.json}"
  FRONTDOOR_H1_USER=pocket-frontdoor
  HARDENING_STRIP_GROUPS=(sudo admin wheel lxd docker disk)
  HARDENING_ACTIVE=0
  HARDENING_PROBLEMS=()
  FRONTDOOR_RUN_USER="$AGENT_USER"
}

valid_unix_name() { [[ $1 =~ ^[a-z_][a-z0-9_-]{0,31}$ ]]; }

# ---------- sudoers ----------

# Allowlist der Agenten-Kennung: nur feste Argumentvektoren ("" = keine Argumente), keine Platzhalter.
# Einzige Ausnahme: pocket-site prüft Unterbefehl, Name, Ordner und Upstream selbst (Spec 016, FR-008).
hardening_sudoers_agent() {
  local agent="$1" roles="$2" b="$TOOL_DIR" role
  valid_unix_name "$agent" || return 1
  cat <<EOF
# Von Pocket Concierge verwaltet (Härtung H1, Spec 016). Nicht von Hand ändern: setup-host.sh überschreibt.
# Die Agenten-Kennung hat kein allgemeines sudo mehr; alles andere läuft über pocket-priv (Broker, Freigabe auf /broker/ im Tailnet).
Defaults:$agent env_reset
Defaults:$agent secure_path="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
Cmnd_Alias POCKET_H1_FIXED = $b/pocket-update "", \\
  $b/pocket-status "", \\
  $b/pocket-web-password --status, \\
  $b/pocket-web-login status, \\
  $b/pocket-web-login check, \\
  $b/pocket-broker status, \\
  $b/pocket-broker status --short, \\
  $b/pocket-broker lock, \\
  $b/pocket-restart server, \\
  $b/pocket-restart watch, \\
EOF
  for role in $roles; do
    [[ $role =~ ^[a-z][a-z0-9-]{0,30}$ ]] || continue
    printf '  %s/pocket-restart role %s, \\\n' "$b" "$role"
  done
  cat <<EOF
  $b/pocket-restart frontdoor
Cmnd_Alias POCKET_H1_WRAPPER = $b/pocket-site
$agent ALL=(root) NOPASSWD: POCKET_H1_FIXED, POCKET_H1_WRAPPER
EOF
}

hardening_sudoers_admin() {
  valid_unix_name "$1" || return 1
  cat <<EOF
# Von Pocket Concierge verwaltet (Härtung H1, Spec 016): Admin-Kennung des Menschen.
# Schutz ist der Zugang (Tailscale-SSH-ACL bzw. Schlüssel). Mit sudo-Passwort: NOPASSWD: entfernen.
$1 ALL=(ALL:ALL) NOPASSWD: ALL
EOF
}

# Inhalt von stdin nach <ziel>, nur wenn visudo ihn annimmt. Temporäre Datei mit Punkt im Namen: sudo liest sie
# nicht (includedir ignoriert Namen mit '.').
hardening_install_sudoers() {
  local dest="$1" tmp
  tmp="$dest.pocket-tmp"
  (umask 0337; cat > "$tmp") || return 1
  if ! "$VISUDO" -cq -f "$tmp" >/dev/null 2>&1; then
    warn "Härtung: $dest wäre ungültig (visudo -c), nicht übernommen"
    rm -f "$tmp"
    return 1
  fi
  chmod 0440 "$tmp"
  [[ $EUID -eq 0 ]] && chown root:root "$tmp"
  if cmp -s "$tmp" "$dest"; then rm -f "$tmp"; else mv -f "$tmp" "$dest"; fi
}

# Hat <user> laut sudo noch eine Regel für alle Befehle?
hardening_has_all() {
  local out
  out="$("$SUDO_BIN" -n -l -U "$1" 2>/dev/null || true)"   # erst lesen: grep -q mit pipefail gäbe SIGPIPE
  grep -Eq '(\)|:)[[:space:]]*ALL[[:space:]]*$' <<<"$out"
}

# Ist <user> Mitglied der Gruppe <gruppe>?
in_group() {
  local groups
  groups="$(id -nG "$1" 2>/dev/null || true)"
  [[ " $groups " == *" $2 "* ]]
}

# ---------- Vorbedingungen ----------

# Probleme der Admin-Kennung, eine Zeile je Problem (leer = in Ordnung).
hardening_admin_problems() {
  local entry home shell confirmed
  if [[ -z $ADMIN_USER ]]; then
    echo "POCKET_CONCIERGE_ADMIN_USER fehlt (sudo pocket-hardening prepare --admin <name>)"; return
  fi
  if ! valid_unix_name "$ADMIN_USER" || [[ $ADMIN_USER == root || $ADMIN_USER == "$AGENT_USER" ]]; then
    echo "Admin-Kennung '$ADMIN_USER' ungültig (nicht root, nicht die Agenten-Kennung)"; return
  fi
  entry="$(getent passwd "$ADMIN_USER" || true)"
  if [[ -z $entry ]]; then
    echo "Kennung $ADMIN_USER existiert nicht (sudo pocket-hardening prepare)"; return
  fi
  home="$(cut -d: -f6 <<<"$entry")"
  shell="$(cut -d: -f7 <<<"$entry")"
  [[ -d $home ]] || echo "Home von $ADMIN_USER fehlt ($home)"
  case $shell in */nologin|*/false|"") echo "$ADMIN_USER hat keine Login-Shell ($shell)" ;; esac
  if [[ ! -f $ADMIN_SUDOERS ]] || ! "$VISUDO" -cq -f "$ADMIN_SUDOERS" >/dev/null 2>&1; then
    echo "sudoers für $ADMIN_USER fehlt oder ist ungültig ($ADMIN_SUDOERS; sudo pocket-hardening prepare)"
  elif ! hardening_has_all "$ADMIN_USER"; then
    echo "sudo -l -U $ADMIN_USER zeigt keine Regel für alle Befehle"
  fi
  confirmed="$(sed -n 's/^user=//p' "$HARDENING_DIR/admin-confirmed" 2>/dev/null | tail -1)"
  [[ $confirmed == "$ADMIN_USER" ]] ||
    echo "Login mit $ADMIN_USER nicht bestätigt (als $ADMIN_USER per SSH anmelden: sudo pocket-hardening confirm-admin)"
}

# Klon und alle Ordner darüber root-eigen und nicht schreibbar für Gruppe/Andere (sonst ist jede sudoers-Zeile
# ein Weg zu root). Eine Zeile je Problem.
hardening_tree_problems() {
  local dir="$1" p bad
  p="$(readlink -f "$dir")"
  while :; do
    if [[ $(stat -c %u "$p" 2>/dev/null) != 0 ]]; then echo "$p gehört nicht root"; return; fi
    if (( 8#$(stat -c %a "$p") & 8#022 )); then echo "$p ist für Gruppe oder Andere schreibbar"; return; fi
    [[ $p == / ]] && break
    p="$(dirname "$p")"
  done
  bad="$(find "$dir" -xdev \( ! -uid 0 -o -perm /022 \) ! -type l -print -quit 2>/dev/null || true)"
  [[ -z $bad ]] || echo "$bad gehört nicht root oder ist schreibbar (ganzer Klon $dir muss root gehören)"
}

hardening_broker_problems() {
  if [[ ${BROKER_ENABLED:-${POCKET_CONCIERGE_BROKER:-1}} == 0 ]]; then
    warn "Härtung: Broker abgeschaltet, privilegierte Aktionen und pocket-update mit host/-Änderungen nur über die Admin-Kennung"
    return
  fi
  hardening_zone_problems
}

# Zonenbindung (Korrektur 2026-11-30, gebaut mit Spec 065): Im Tailnet reicht die Tailscale-Identität, auch für
# Ändern im Broker. Zeigt tailscale serve auf einen TCP-Port an 127.0.0.1, kann jeder lokale Prozess (also jede
# Rolle) die Kopfzeilen von Tailscale nachahmen und hätte dieselben Rechte; dann schützt H1 nicht.
# Vorbedingung: Schalter POCKET_CONCIERGE_TAILNET_SOCKET=1 (pocket-server und Web-Sockets nur für die Frontdoor)
# und jeder Handler von tailscale serve zeigt auf einen Unix-Socket (unix:/…); einzige Ausnahme sind
# Funnel-Handler auf den öffentlichen Eingang der Frontdoor (dort gilt nie Tailnet).
# Quelle: HARDENING_SERVE_JSON (Tests) oder tailscale serve status --json.
hardening_zone_problems() {
  local json pub="${FRONTDOOR_PUBLIC_PORT:-$((${POCKET_CONCIERGE_FRONTDOOR_PORT:-8080} + 1))}"
  if [[ ${POCKET_CONCIERGE_TAILNET_SOCKET:-0} != 1 ]]; then
    echo "Tailnet-Tür aus: POCKET_CONCIERGE_TAILNET_SOCKET=1 setzen und sudo pocket-update (docs/anleitung-tailnet-tuer.md, Spec 065)"
  fi
  if [[ -n ${HARDENING_SERVE_JSON:-} ]]; then
    json="$(cat "$HARDENING_SERVE_JSON" 2>/dev/null)"
  elif command -v tailscale >/dev/null 2>&1; then
    json="$(timeout 10 tailscale serve status --json 2>/dev/null || true)"
  fi
  if [[ -z ${json:-} ]]; then
    echo "tailscale serve nicht lesbar: Zonenbindung des Tailnets unbekannt"
    return
  fi
  if ! printf '%s' "$json" | jq -e --arg pub ":$pub" '
      [(.AllowFunnel // {}) | to_entries[] | select(.value) | .key] as $open
      | [(.Web // {}) | to_entries[] | .key as $k | (.value.Handlers // {})[]
         | {p: (.Proxy // ""), funnel: (($open | index($k)) != null)}] as $h
      | ([$h[] | select(.p | startswith("unix:"))] | length) > 0
        and all($h[]; (.p | startswith("unix:"))
                      or (.funnel and (.p | (endswith($pub) or endswith($pub + "/")))))' \
      >/dev/null 2>&1; then
    echo "Tailnet-Zone über 127.0.0.1 fälschbar: tailscale serve zeigt nicht (nur) auf den Unix-Socket der Frontdoor (Spec 065: POCKET_CONCIERGE_TAILNET_SOCKET=1, sudo pocket-update)"
  fi
}

# Setzt HARDENING_ACTIVE (0/1), HARDENING_PROBLEMS und FRONTDOOR_RUN_USER. Ändert nichts.
hardening_preflight() {
  local repo="${1:-${REPO_DIR:-/opt/pocket-concierge}}" line
  HARDENING_ACTIVE=0
  HARDENING_PROBLEMS=()
  FRONTDOOR_RUN_USER="$AGENT_USER"
  [[ $HARDENING == 1 ]] || return 0
  while IFS= read -r line; do [[ -n $line ]] && HARDENING_PROBLEMS+=("$line"); done < <(
    hardening_admin_problems
    hardening_tree_problems "$repo"
    hardening_broker_problems)
  if ((${#HARDENING_PROBLEMS[@]})); then
    if [[ -e $HARDENING_DIR/active ]]; then
      # Schon aktiv: nie still zurücknehmen (das gäbe Rollen root zurück), nur laut warnen.
      warn "Härtung H1 bleibt aktiv, aber es gibt Probleme (Rückweg nur bewusst: sudo pocket-hardening off):"
      for line in "${HARDENING_PROBLEMS[@]}"; do warn "  - $line"; done
    else
      warn "Härtung H1 NICHT aktiviert, es fehlt (sudo bleibt wie bisher):"
      for line in "${HARDENING_PROBLEMS[@]}"; do warn "  - $line"; done
      warn "Anleitung: docs/anleitung-haertung.md; Prüfen: sudo pocket-hardening check"
      return 1
    fi
  fi
  HARDENING_ACTIVE=1
  FRONTDOOR_RUN_USER="$FRONTDOOR_H1_USER"
}

# ---------- Aktivieren und Rückweg ----------

hardening_frontdoor_user() {
  local group
  group="$(id -gn "$AGENT_USER")"
  id "$FRONTDOOR_H1_USER" >/dev/null 2>&1 || useradd --system --user-group --home-dir /nonexistent \
    --no-create-home --shell /usr/sbin/nologin "$FRONTDOOR_H1_USER"
  # Gruppe der Agenten-Kennung: statische Seiten der Rollen lesen (Home 0750)
  in_group "$FRONTDOOR_H1_USER" "$group" || usermod -a -G "$group" "$FRONTDOOR_H1_USER"
}

# Zeilen der Agenten-Kennung in anderen sudoers-Dateien auskommentieren (Original einmal gesichert).
hardening_strip_files() {
  local f name backup="$HARDENING_DIR/backup/sudoers" tmp
  install -d -m 0755 "$HARDENING_DIR"
  install -d -m 0700 "$HARDENING_DIR/backup" "$backup"
  for f in "$SUDOERS_DIR"/*; do
    [[ -f $f ]] || continue
    name="$(basename "$f")"
    [[ $f == "$AGENT_SUDOERS" || $f == "$ADMIN_SUDOERS" || $name == *.* || $name == *~ ]] && continue
    grep -Eq "^[[:space:]]*${AGENT_USER}[[:space:]]" "$f" || continue
    [[ -e $backup/$name ]] || cp -p "$f" "$backup/$name"
    tmp="$f.pocket-tmp"
    sed -E "s/^([[:space:]]*${AGENT_USER}[[:space:]].*)$/# pocket-h1 (Spec 016): \\1/" "$f" > "$tmp"
    if "$VISUDO" -cq -f "$tmp" >/dev/null 2>&1; then
      chmod 0440 "$tmp"
      mv -f "$tmp" "$f"
      log "Härtung: allgemeines sudo der Agenten-Kennung in $f auskommentiert (Sicherung: $backup/$name)"
    else
      rm -f "$tmp"
      warn "Härtung: $f nach Änderung ungültig, unverändert gelassen"
    fi
  done
}

hardening_strip_groups() {
  local g file="$HARDENING_DIR/backup/groups"
  for g in "${HARDENING_STRIP_GROUPS[@]}"; do
    in_group "$AGENT_USER" "$g" || continue
    grep -qx "$g" "$file" 2>/dev/null || echo "$g" >> "$file"
    gpasswd -d "$AGENT_USER" "$g" >/dev/null && log "Härtung: $AGENT_USER aus Gruppe $g entfernt"
  done
}

hardening_apply() {
  local roles="${POCKET_CONCIERGE_ROLES:-}"
  ((HARDENING_ACTIVE)) || return 0
  install -d -m 0755 "$HARDENING_DIR"
  if ! hardening_sudoers_agent "$AGENT_USER" "$roles" | hardening_install_sudoers "$AGENT_SUDOERS"; then
    warn "Härtung: Allowlist ungültig, allgemeines sudo bleibt"
    return 1
  fi
  hardening_strip_files
  hardening_strip_groups
  if hardening_has_all "$AGENT_USER"; then
    warn "Härtung: $AGENT_USER hat laut sudo -l -U weiter eine Regel für alle Befehle (eigene Datei in $SUDOERS_DIR oder /etc/sudoers?)"
  fi
  printf 'since=%s\nagent=%s\nadmin=%s\n' "$(date -u +%FT%TZ)" "$AGENT_USER" "$ADMIN_USER" > "$HARDENING_DIR/active.tmp"
  if [[ -e $HARDENING_DIR/active ]]; then rm -f "$HARDENING_DIR/active.tmp"; else mv "$HARDENING_DIR/active.tmp" "$HARDENING_DIR/active"; fi
  systemctl enable --now pocket-privd.socket >/dev/null 2>&1 || warn "Härtung: pocket-privd.socket startet nicht"
  log "Härtung H1 aktiv: $AGENT_USER nur mit Allowlist ($AGENT_SUDOERS), Admin-Kennung $ADMIN_USER, Helfer pocket-privd"
}

hardening_revert() {
  local f g backup="$HARDENING_DIR/backup"
  [[ -e $HARDENING_DIR/active || -d $backup ]] || return 0
  log "Härtung H1: Rückweg (Schalter 0), allgemeines sudo der Agenten-Kennung wiederherstellen"
  for f in "$backup"/sudoers/*; do
    [[ -f $f ]] || continue
    if "$VISUDO" -cq -f "$f" >/dev/null 2>&1; then
      cp -p "$f" "$SUDOERS_DIR/$(basename "$f").pocket-tmp" &&
        mv -f "$SUDOERS_DIR/$(basename "$f").pocket-tmp" "$SUDOERS_DIR/$(basename "$f")"
      log "Härtung: $SUDOERS_DIR/$(basename "$f") wiederhergestellt"
    else
      warn "Härtung: Sicherung $f ungültig, nicht zurückkopiert"
    fi
  done
  if [[ -r $backup/groups ]]; then
    while IFS= read -r g; do
      [[ -n $g ]] && getent group "$g" >/dev/null && usermod -a -G "$g" "$AGENT_USER" && log "Härtung: $AGENT_USER wieder in Gruppe $g"
    done < "$backup/groups"
  fi
  rm -f "$AGENT_SUDOERS"
  systemctl disable --now pocket-privd.socket >/dev/null 2>&1 || true
  mv "$backup" "$backup.$(date +%Y%m%d%H%M%S)" 2>/dev/null || true
  rm -f "$HARDENING_DIR/active"
  log "Härtung H1 aus. Die Admin-Kennung $ADMIN_USER bleibt."
}

# ---------- pocket-update ----------

# Positivliste: Pfade, die root weder ausführt noch installiert (Spec 016, FR-016). Seit Spec 065 ohne server/web/:
# Die Web-Oberfläche läuft auf derselben Herkunft wie /broker/ und braucht deshalb eine Freigabe.
hardening_update_free_path() {
  case $1 in
    docs/?*|specs/?*|README.md) return 0 ;;
    *) return 1 ;;
  esac
}

# Liest Pfade (eine Zeile je Pfad) von stdin; gibt die außerhalb der Positivliste aus. Exit 0 = alle frei.
hardening_update_outside() {
  local p rc=0
  while IFS= read -r p; do
    [[ -n $p ]] || continue
    hardening_update_free_path "$p" || { printf '%s\n' "$p"; rc=1; }
  done
  return "$rc"
}

# Eine Zeile für pocket-status.
hardening_status_line() {
  if [[ -e $HARDENING_DIR/active ]]; then
    printf 'Härtung: H1 aktiv (Admin-Kennung %s, Agent nur Allowlist, privilegierte Aktionen: pocket-priv)\n' "${ADMIN_USER:-?}"
  elif [[ $HARDENING == 1 ]]; then
    printf 'Härtung: H1 eingeschaltet, aber NICHT aktiv (Vorbedingungen fehlen: sudo pocket-hardening check)\n'
  else
    printf 'Härtung: aus (POCKET_CONCIERGE_HARDENING=0)\n'
  fi
}
