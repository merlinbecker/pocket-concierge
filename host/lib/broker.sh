# shellcheck shell=bash
# shellcheck disable=SC2034  # BROKER_* und OPENBAO_* lesen die einbindenden Skripte
# Rechte-Broker (Spec 005): OpenBao installieren und einrichten, pocket-broker vorbereiten, Dienste starten.
# Von setup-host.sh, pocket-broker, pocket-status und den Tests eingebunden.
# Braucht log und warn sowie CONF_DIR, REPO_DIR, POCKET_CONCIERGE_ROLES (nur setup).
#
# Schalter in pocket-concierge.env:
#   POCKET_CONCIERGE_BROKER=1               Broker und OpenBao (Standard 1; 0 = aus, Daten bleiben)
#   POCKET_OPENBAO_VERSION=2.7.3            Version von OpenBao (Standard: unten festgelegt)
#   POCKET_OPENBAO_SHA256=…                 Pflicht, wenn die Version abweicht (SHA-256 des tar.gz)
#   POCKET_CONCIERGE_BROKER_DELIVER=pocket-server   Dienste, die Credential-Dateien bekommen dürfen
#   POCKET_CONCIERGE_BROKER_GITHUB=1        Spec 022: gh.sock und Git-Gateway (Standard 1; Umstellen der Rollen
#                                           macht erst pocket-github-mode, nie pocket-update)
#   POCKET_CONCIERGE_BROKER_GIT_PORT=7380   Port des Git-Gateways auf 127.0.0.1
#   POCKET_CONCIERGE_MCP_VORSCHLAG="<dienst>:<rolle>[,<rolle>…][:lesen]"   Spec 059: offene Anfrage „MCP-Dienst
#                                           verbinden“ mit vorbereiteten Freigaben (mehrere durch ';'), z. B.
#                                           "plaud:rolle-a,rolle-b:lesen"; der Broker legt sie beim Start an
# Mit Härtung H1 (Spec 016, HARDENING_ACTIVE=1 aus host/lib/hardening.sh) zusätzlich PKB_HARDENING=1.

BROKER_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Festgelegte Version und Prüfsummen (aus checksums.txt des Releases, dessen GPG-Signatur geprüft wurde).
# Beim Anheben: neue Version und SHA-256 eintragen und die Signatur einmal prüfen (docs/anleitung-broker.md).
OPENBAO_DEFAULT_VERSION=2.7.3
declare -A OPENBAO_DEFAULT_SHA256=(
  [amd64]=131df9a21cf3dd2dff47107110b369c9974cbdaa482bcbc723b81b3403c68ecd
  [arm64]=b505b07af4206fdf0e81b747fcb7e9e63f2c2b05e26ead973cce62d0ed07d0e0
)
# Signaturschlüssel von OpenBao (öffentlich, im Repo) und sein Fingerabdruck
OPENBAO_GPG_KEY_FILE="$BROKER_LIB/openbao-gpg-pub-20240618.asc"
OPENBAO_GPG_FPR=66D15FDD87287219C8E15478D200CD702853E6D0

broker_settings() {
  BROKER_ENABLED="${POCKET_CONCIERGE_BROKER:-1}"
  [[ $BROKER_ENABLED == 0 ]] || BROKER_ENABLED=1
  BROKER_USER=pocket-broker
  OPENBAO_USER=openbao
  BROKER_DATA="${POCKET_BROKER_DATA:-/var/lib/pocket-broker}"
  BROKER_RUN="${POCKET_BROKER_RUN:-/run/pocket-broker}"
  BROKER_ENV="${POCKET_BROKER_ENV:-$CONF_DIR/broker.env}"
  BROKER_CREDSTORE="${POCKET_BROKER_CREDSTORE:-/etc/credstore.encrypted}"
  BROKER_CREDSTORE_PLAIN="${POCKET_BROKER_CREDSTORE_PLAIN:-/etc/credstore}"
  BROKER_CRED_ROOT="${POCKET_BROKER_CRED_ROOT:-$CONF_DIR/credentials}"
  # Spec 061: geschützte Kopie der Claude-Anmeldung für den Start der Rollen (EnvironmentFile=- der Units)
  BROKER_CLAUDE_ENV="${POCKET_BROKER_CLAUDE_ENV:-$BROKER_CRED_ROOT/claude-anmeldung.env}"
  # Spec 069: öffentlicher Schlüssel zum Prüfen bezeugter Inbox-Absender (pocket-inbox verify)
  BROKER_ATTEST_PUB="${POCKET_INBOX_ATTEST_PUB:-$CONF_DIR/inbox-attest.pub}"
  BROKER_UNITS=(openbao.service pocket-broker.service pocket-broker-spool.path)
  OPENBAO_VERSION="${POCKET_OPENBAO_VERSION:-$OPENBAO_DEFAULT_VERSION}"
  OPENBAO_SHA256="${POCKET_OPENBAO_SHA256:-}"
  OPENBAO_PREFIX="${POCKET_OPENBAO_PREFIX:-/usr/local/lib/openbao}"
  OPENBAO_BIN_LINK="${POCKET_OPENBAO_BIN_LINK:-/usr/local/bin/bao}"
  OPENBAO_CONF_DIR="${POCKET_OPENBAO_CONF_DIR:-/etc/openbao}"
  OPENBAO_URL="${POCKET_OPENBAO_URL:-https://github.com/openbao/openbao/releases/download}"
}

openbao_arch() {
  case "$(uname -m)" in
    x86_64|amd64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) return 1 ;;
  esac
}

# Erwartete SHA-256 für Version und Architektur. Abweichende Version nur mit POCKET_OPENBAO_SHA256.
openbao_expected_sha() {
  local arch="$1"
  if [[ -n $OPENBAO_SHA256 ]]; then
    printf '%s\n' "$OPENBAO_SHA256"
  elif [[ $OPENBAO_VERSION == "$OPENBAO_DEFAULT_VERSION" && -n ${OPENBAO_DEFAULT_SHA256[$arch]:-} ]]; then
    printf '%s\n' "${OPENBAO_DEFAULT_SHA256[$arch]}"
  else
    return 1
  fi
}

# Prüft in <dir>: Signatur von checksums.txt (GPG, Schlüssel aus dem Repo mit festem Fingerabdruck),
# Eintrag der Datei in checksums.txt und die festgelegte SHA-256. Exit 0 nur, wenn alles stimmt.
openbao_verify() {
  local dir="$1" file="$2" expected="$3" gnupg listed actual fpr
  [[ $expected =~ ^[0-9a-f]{64}$ ]] || { warn "OpenBao: erwartete SHA-256 fehlt oder ist ungültig"; return 1; }
  gnupg="$(mktemp -d)"
  if ! gpg --batch --quiet --homedir "$gnupg" --dearmor < "$OPENBAO_GPG_KEY_FILE" > "$gnupg/openbao.gpg" 2>/dev/null; then
    warn "OpenBao: Signaturschlüssel nicht lesbar ($OPENBAO_GPG_KEY_FILE)"; rm -rf "$gnupg"; return 1
  fi
  fpr="$(gpg --batch --homedir "$gnupg" --with-colons --show-keys "$gnupg/openbao.gpg" 2>/dev/null | awk -F: '$1=="fpr"{print $10; exit}')"
  if [[ $fpr != "$OPENBAO_GPG_FPR" ]]; then
    warn "OpenBao: Fingerabdruck des Schlüssels stimmt nicht ($fpr)"; rm -rf "$gnupg"; return 1
  fi
  if ! gpgv --keyring "$gnupg/openbao.gpg" "$dir/checksums.txt.gpgsig" "$dir/checksums.txt" >/dev/null 2>&1; then
    warn "OpenBao: GPG-Signatur von checksums.txt ungültig"; rm -rf "$gnupg"; return 1
  fi
  rm -rf "$gnupg"
  listed="$(awk -v f="$file" '$2==f {print $1}' "$dir/checksums.txt")"
  if [[ $listed != "$expected" ]]; then
    warn "OpenBao: SHA-256 in checksums.txt ($listed) passt nicht zur festgelegten ($expected)"; return 1
  fi
  actual="$(sha256sum "$dir/$file" | cut -d' ' -f1)"
  if [[ $actual != "$expected" ]]; then
    warn "OpenBao: SHA-256 der Datei stimmt nicht"; return 1
  fi
}

# Lädt die festgelegte Version, prüft Signatur und Prüfsumme und installiert nach $OPENBAO_PREFIX/<version>/bao.
openbao_install() {
  local arch expected file tmp dest
  if ! arch="$(openbao_arch)"; then warn "OpenBao: Architektur $(uname -m) nicht unterstützt"; return 1; fi
  if ! expected="$(openbao_expected_sha "$arch")"; then
    warn "OpenBao: Version $OPENBAO_VERSION weicht von $OPENBAO_DEFAULT_VERSION ab, dafür POCKET_OPENBAO_SHA256 setzen"
    return 1
  fi
  dest="$OPENBAO_PREFIX/$OPENBAO_VERSION"
  if [[ -x $dest/bao && $(cat "$dest/.sha256" 2>/dev/null) == "$expected" ]]; then
    ln -sfn "$dest/bao" "$OPENBAO_BIN_LINK"
    return 0
  fi
  file="openbao_${OPENBAO_VERSION}_linux_${arch}.tar.gz"
  log "OpenBao $OPENBAO_VERSION herunterladen und prüfen"
  tmp="$(mktemp -d)"
  if ! curl -fsSL --retry 2 -o "$tmp/$file" "$OPENBAO_URL/v$OPENBAO_VERSION/$file" \
      || ! curl -fsSL --retry 2 -o "$tmp/checksums.txt" "$OPENBAO_URL/v$OPENBAO_VERSION/checksums.txt" \
      || ! curl -fsSL --retry 2 -o "$tmp/checksums.txt.gpgsig" "$OPENBAO_URL/v$OPENBAO_VERSION/checksums.txt.gpgsig"; then
    warn "OpenBao: Download fehlgeschlagen"; rm -rf "$tmp"; return 1
  fi
  if ! openbao_verify "$tmp" "$file" "$expected"; then rm -rf "$tmp"; return 1; fi
  mkdir -p "$tmp/x" "$dest"
  if ! tar -xzf "$tmp/$file" -C "$tmp/x" bao; then warn "OpenBao: Archiv ohne bao"; rm -rf "$tmp"; return 1; fi
  install -m 0755 "$tmp/x/bao" "$dest/bao.new"
  [[ $EUID -ne 0 ]] || chown root:root "$dest/bao.new"
  mv -f "$dest/bao.new" "$dest/bao"
  printf '%s\n' "$expected" > "$dest/.sha256"
  rm -rf "$tmp"
  ln -sfn "$dest/bao" "$OPENBAO_BIN_LINK"
  OPENBAO_CHANGED=1
  log "OpenBao $OPENBAO_VERSION installiert ($dest/bao, Signatur und SHA-256 geprüft)"
}

# Konfiguration von OpenBao: nur Unix-Socket, keine UI, kein Cluster, Speicher pebbledb.
# openbao_config <datenordner> <socket> <socket-user> <socket-group> [<modus>]
openbao_config() {
  cat <<EOF
# Von Pocket Concierge verwaltet (host/lib/broker.sh, Spec 005). Nicht von Hand ändern.
# Nur Unix-Socket (kein TCP), keine eingebaute UI, kein Cluster-Port, Speicher pebbledb.
ui = false
disable_clustering = true
log_level = "warn"

storage "pebbledb" {
  path = "$1"
}

listener "unix" {
  address = "$2"
  socket_mode = "${5:-0660}"
  socket_user = "$3"
  socket_group = "$4"
}
EOF
}

# broker.env: ohne Geheimnisse. Die Allowlist der Tailscale-Logins kommt aus server.env (PDC_ALLOWED_LOGINS).
broker_env() {
  local logins=""
  if [[ -r $CONF_DIR/server.env ]]; then
    logins="$(sed -n 's/^PDC_ALLOWED_LOGINS=//p' "$CONF_DIR/server.env" | tail -1 | tr -d "\"' ")"
  fi
  cat <<EOF
# Von setup-host.sh verwaltet (Spec 005): wird bei jedem Lauf neu geschrieben. Keine Geheimnisse.
# Einstellungen über pocket-concierge.env (POCKET_CONCIERGE_BROKER_*), Logins aus server.env.
PKB_ALLOWED_LOGINS=$logins
PKB_ROLES=${POCKET_CONCIERGE_ROLES:-}
PKB_CONCIERGE_ROLE=${POCKET_CONCIERGE_BROKER_CONCIERGE:-concierge}
PKB_DELIVER_TARGETS=${POCKET_CONCIERGE_BROKER_DELIVER:-pocket-server}
EOF
  # Spec 022: nur Abweichungen vom Standard (gh.sock und Gateway an, Port 7380), damit broker.env sonst gleich bleibt
  if [[ ${POCKET_CONCIERGE_BROKER_GITHUB:-1} == 0 ]]; then
    printf 'PKB_GITHUB=0\n'
  fi
  if [[ -n ${POCKET_CONCIERGE_BROKER_GIT_PORT:-} && ${POCKET_CONCIERGE_BROKER_GIT_PORT} =~ ^[0-9]+$ ]]; then
    printf 'PKB_GIT_PORT=%s\n' "$POCKET_CONCIERGE_BROKER_GIT_PORT"
  fi
  # Spec 059: offene Anfragen für MCP-Dienste (nur wenn gesetzt; nur harmlose Zeichen in broker.env)
  if [[ -n ${POCKET_CONCIERGE_MCP_VORSCHLAG:-} ]]; then
    if [[ $POCKET_CONCIERGE_MCP_VORSCHLAG =~ ^[a-zA-Z0-9,:\;+_.\ -]{1,1000}$ ]]; then
      printf 'PKB_MCP_VORSCHLAG=%s\n' "$POCKET_CONCIERGE_MCP_VORSCHLAG"
    else
      warn "Broker: POCKET_CONCIERGE_MCP_VORSCHLAG enthält ungültige Zeichen, nicht übernommen"
    fi
  fi
  # Spec 070: Repos, die der Sammel-Eintrag auf /broker/ nicht vorauswählt (nur wenn gesetzt; owner/repo mit Komma)
  if [[ -n ${POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE:-} ]]; then
    if [[ $POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE =~ ^[a-zA-Z0-9,/_.\ -]{1,4000}$ ]]; then
      printf 'PKB_GITHUB_BULK_EXCLUDE=%s\n' "$POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE"
    else
      warn "Broker: POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE enthält ungültige Zeichen, nicht übernommen"
    fi
  fi
  # Spec 061: claude für „Claude neu anmelden“ (Ordner der Versionen; die Broker-Unit bindet ihn nur lesend ein)
  if [[ -n ${USER_HOME:-} ]]; then
    printf 'PKB_CLAUDE_BIN=%s/.local/share/claude/versions\n' "$USER_HOME"
  fi
  # Härtung H1 (Spec 016): privilegierte Aktionen, Web-Socket nur aus der Frontdoor.
  # Ohne H1 keine Zeile, damit broker.env unverändert bleibt.
  if [[ ${HARDENING_ACTIVE:-0} == 1 ]]; then
    printf 'PKB_HARDENING=1\n'
  fi
}

broker_users() {
  getent group "$BROKER_USER" >/dev/null || groupadd --system "$BROKER_USER"
  id "$BROKER_USER" >/dev/null 2>&1 || useradd --system --gid "$BROKER_USER" --home-dir "$BROKER_DATA" \
    --no-create-home --shell /usr/sbin/nologin "$BROKER_USER"
  id "$OPENBAO_USER" >/dev/null 2>&1 || useradd --system --user-group --home-dir /var/lib/openbao \
    --no-create-home --shell /usr/sbin/nologin "$OPENBAO_USER"
  # OpenBao legt den Socket mit Gruppe pocket-broker an; dafür muss es Mitglied sein.
  id -nG "$OPENBAO_USER" | tr ' ' '\n' | grep -qx "$BROKER_USER" || usermod -a -G "$BROKER_USER" "$OPENBAO_USER"
}

broker_venv() {
  local dir="$REPO_DIR/broker" venv="$REPO_DIR/broker/.venv" sum
  sum="$(sha256sum "$dir/requirements.txt" | cut -d' ' -f1)"
  if [[ -x $venv/bin/python && $(cat "$venv/.requirements.sha256" 2>/dev/null) == "$sum" ]]; then
    return 0
  fi
  log "Broker: Python-Umgebung ($venv)"
  [[ -x $venv/bin/python ]] || python3 -m venv "$venv" || return 1
  "$venv/bin/pip" install --quiet --disable-pip-version-check -r "$dir/requirements.txt" || return 1
  # Passkeys entfallen (Nachtrag 2026-11-30): py_webauthn aus einer älteren Umgebung entfernen
  "$venv/bin/pip" uninstall --quiet --yes webauthn >/dev/null 2>&1 || true
  echo "$sum" > "$venv/.requirements.sha256"
}

# Spec 069: Schlüssel zum Bezeugen von Inbox-Absendern. Der private Teil liegt nur im Datenordner des Brokers
# (0600, Kennung pocket-broker), der öffentliche lesbar in $CONF_DIR. Einmal erzeugt, danach bleibt er; abgeglichen
# wird nur der öffentliche Teil. Neuer Schlüssel: privaten löschen, pocket-update (alte Aufträge gelten dann als
# ungültig bezeugt, Inhalte bleiben lesbar).
broker_attest_key() {
  local key="$BROKER_DATA/inbox-attest.key" pub="$BROKER_ATTEST_PUB"
  command -v openssl >/dev/null || { warn "Broker: openssl fehlt, Inbox-Absender bleiben unbezeugt"; return 0; }
  install -d -m 0700 "$BROKER_DATA"
  [[ $EUID -ne 0 ]] || chown "$BROKER_USER:$BROKER_USER" "$BROKER_DATA"
  if [[ ! -s $key ]]; then
    if ! (umask 077; openssl genpkey -algorithm ed25519 -out "$key.tmp" 2>/dev/null); then
      rm -f "$key.tmp"
      warn "Broker: Schlüssel zum Bezeugen nicht erzeugt, Inbox-Absender bleiben unbezeugt"
      return 0
    fi
    [[ $EUID -ne 0 ]] || chown "$BROKER_USER:$BROKER_USER" "$key.tmp"
    chmod 0600 "$key.tmp"
    mv -f "$key.tmp" "$key"
    log "Broker: Schlüssel zum Bezeugen von Inbox-Absendern erzeugt (Spec 069)"
  fi
  openssl pkey -in "$key" -pubout -out "$pub.tmp" 2>/dev/null || { rm -f "$pub.tmp"; warn "Broker: Schlüssel zum Bezeugen unlesbar"; return 0; }
  chmod 0644 "$pub.tmp"
  if cmp -s "$pub.tmp" "$pub"; then rm -f "$pub.tmp"; else mv -f "$pub.tmp" "$pub"; fi
}

# Einrichten und starten. Scheitert ein Teil (z. B. Download), läuft der Rest weiter: Der Broker meldet
# dann „Tresor nicht erreichbar“, Rollen bekommen Exit-Code 75.
setup_broker() {
  if [[ $BROKER_ENABLED != 1 ]]; then
    log "Broker: abgeschaltet (POCKET_CONCIERGE_BROKER=0), Dienste angehalten, Daten bleiben"
    systemctl disable --now "${BROKER_UNITS[@]}" >/dev/null 2>&1 || true
    return 0
  fi
  # gpg und gpgv für die Signaturprüfung von OpenBao
  dpkg -s gnupg >/dev/null 2>&1 || { apt-get update -qq; apt-get install -y -qq gnupg; } || true
  broker_users
  local hcl="$OPENBAO_CONF_DIR/openbao.hcl" bao_ok=0
  OPENBAO_CHANGED=0
  if openbao_install; then bao_ok=1; else warn "Broker: OpenBao nicht installiert, der Tresor bleibt aus"; fi
  install -d -m 0750 -o root -g "$OPENBAO_USER" "$OPENBAO_CONF_DIR"
  openbao_config /var/lib/openbao/data /run/openbao/openbao.sock "$OPENBAO_USER" "$BROKER_USER" > "$hcl.tmp"
  chown "root:$OPENBAO_USER" "$hcl.tmp"
  chmod 0640 "$hcl.tmp"
  if cmp -s "$hcl.tmp" "$hcl"; then rm -f "$hcl.tmp"; else mv -f "$hcl.tmp" "$hcl"; OPENBAO_CHANGED=1; fi
  # Neue Binärdatei oder Konfiguration: Neustart nötig, danach ist der Tresor versiegelt.
  if ((OPENBAO_CHANGED)) && systemctl is-active --quiet openbao.service; then
    systemctl restart openbao.service || true
    warn "Broker: OpenBao neu gestartet (neue Version oder Konfiguration), der Tresor ist versiegelt: auf /broker/ entsperren"
  fi
  install -d -m 0755 "$BROKER_CREDSTORE" "$BROKER_CREDSTORE_PLAIN"
  chmod 0700 "$BROKER_CREDSTORE" "$BROKER_CREDSTORE_PLAIN"
  install -d -m 0755 "$BROKER_CRED_ROOT"
  # Spec 034: Kopie der OAuth-Werte für den früheren GitHub-Step-up entfernen (enthielt das Client-Secret)
  if [[ -e $BROKER_CREDSTORE/pocket-broker.github-oauth || -e $BROKER_CREDSTORE_PLAIN/pocket-broker.github-oauth ]]; then
    rm -f "$BROKER_CREDSTORE/pocket-broker.github-oauth" "$BROKER_CREDSTORE_PLAIN/pocket-broker.github-oauth"
    log "Broker: OAuth-Kopie des früheren Step-ups entfernt (Spec 034)"
  fi
  (umask 027; broker_env > "$BROKER_ENV.tmp")
  chown "root:$BROKER_USER" "$BROKER_ENV.tmp"
  chmod 0640 "$BROKER_ENV.tmp"
  if cmp -s "$BROKER_ENV.tmp" "$BROKER_ENV"; then rm -f "$BROKER_ENV.tmp"; else mv -f "$BROKER_ENV.tmp" "$BROKER_ENV"; fi
  grep -qs '^PKB_ALLOWED_LOGINS=..*' "$BROKER_ENV" ||
    warn "Broker: keine Tailscale-Logins (PDC_ALLOWED_LOGINS in server.env), die Seite /broker/ bleibt gesperrt"
  if ((bao_ok)); then
    systemctl enable openbao.service >/dev/null 2>&1 || true
    systemctl start openbao.service || warn "Broker: OpenBao startet nicht (journalctl -u openbao)"
  fi
  broker_attest_key
  if ! broker_venv; then
    warn "Broker: Python-Pakete konnten nicht installiert werden, Broker nicht gestartet"
    return 0
  fi
  if ! runuser -u "$BROKER_USER" -- test -r "$REPO_DIR/broker/pocket_broker/serve.py"; then
    warn "Broker: $REPO_DIR ist für $BROKER_USER nicht lesbar, Broker nicht gestartet"
    return 0
  fi
  systemctl enable pocket-broker.service pocket-broker-spool.path >/dev/null 2>&1 || true
  systemctl restart pocket-broker.service || warn "Broker: Dienst startet nicht (journalctl -u pocket-broker)"
  systemctl restart pocket-broker-spool.path || true
  log "Broker: läuft (Seite /broker/: Tailnet, von außen nur Eigentümer; Rollen: pocket-secret). Status: pocket-broker status"
}

# Für pocket-status: eine Zeile ohne Namen von Geheimnissen.
broker_status_line() {
  local file="$BROKER_RUN/status.json" svc bao
  svc="$(systemctl is-active pocket-broker.service 2>/dev/null || true)"
  bao="$(systemctl is-active openbao.service 2>/dev/null || true)"
  if [[ ! -r $file || $svc != active ]]; then
    printf 'Broker:  Dienst %s, OpenBao %s\n' "${svc:-unbekannt}" "${bao:-unbekannt}"
    return 0
  fi
  jq -r --arg bao "${bao:-?}" '
    def t: if . then (. | strftime("%Y-%m-%d %H:%M")) else "" end;
    "Broker:  läuft, OpenBao \($bao), Tresor " +
    ({"ready":"entsperrt","sealed":"VERSIEGELT seit \(.sealed_since | t) (entsperren auf /broker/)","uninitialized":"nicht eingerichtet (auf /broker/ initialisieren)","unavailable":"nicht erreichbar","no_login":"entsperrt, Broker nicht angemeldet"}[.vault] // .vault) +
    (if .locked then ", ALLES GESPERRT" else "" end) +
    ", offene Anfragen \(.open_requests), Freigaben \(.active_grants)" +
    (if .hardening then ", privilegierte Anfragen offen \(.priv_open // 0)" else "" end) +
    ", Protokoll " + (if .audit_ok then "unverändert" else "GESTÖRT" end)' "$file" 2>/dev/null \
    || printf 'Broker:  läuft (Status nicht lesbar)\n'
  # Spec 059: MCP-Dienste Dritter (nur Anzahlen, keine Namen)
  jq -r 'select((.mcp.total // 0) > 0) | .mcp |
    "MCP:     \(.connected) von \(.total) Dienst(en) verbunden" +
    (if .reconnect > 0 then ", NEU VERBINDEN nötig: \(.reconnect) (auf /broker/, Bereich MCP-Dienste)" else "" end) +
    (if (.proposals // 0) > 0 then ", offene Anfrage zum Verbinden: \(.proposals) (auf /broker/)" else "" end)' \
    "$file" 2>/dev/null || true
  # Spec 061: Claude-Anmeldung der Rollen (nur Zustand und Datum)
  jq -r 'select(.claude) | .claude |
    def d: (.expires | strftime("%Y-%m-%d"));
    "Claude:  " + (if .state == "fehlt" then "Anmeldung im Broker nicht eingetragen (Rollen nur mit eigener Anmeldung; auf /broker/ „Claude neu anmelden“)"
      elif .state == "gueltig" then "Anmeldung gültig bis \(d)"
      elif .state == "bald" then "Anmeldung läuft bald ab: gültig bis \(d), noch \(.days) Tage (auf /broker/ „Claude neu anmelden“)"
      elif .state == "abgelaufen" then "Anmeldung ABGELAUFEN seit \(d) (auf /broker/ „Claude neu anmelden“)"
      else .state end)' \
    "$file" 2>/dev/null || true
  # Spec 062: volle Anmeldung (claude auth login über die Seite), nur Ende und Abo-Art
  jq -r 'select(.claude_full and .claude_full.state != "fehlt") | .claude_full |
    def d: (.expires | strftime("%Y-%m-%d"));
    def sub: (if (.subscription // "") != "" then ", Abo \(.subscription)" else "" end);
    "Claude:  Anmeldung (voll) " + (if .state == "gueltig" then "gültig bis \(d)\(sub)"
      elif .state == "bald" then "läuft bald ab: gültig bis \(d), noch \(.days) Tage (auf /broker/ „Claude neu anmelden (volle Anmeldung …)“)"
      elif .state == "abgelaufen" then "ABGELAUFEN seit \(d) (auf /broker/ „Claude neu anmelden (volle Anmeldung …)“)"
      else .state end)' \
    "$file" 2>/dev/null || true
}
