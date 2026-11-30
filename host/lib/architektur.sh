# shellcheck shell=bash
# Architektur-Seite (Spec 019): PlantUML-Werkzeugkette, Seite /architektur/, Timer.
# Von setup-host.sh, pocket-status, der CI „Docs“ und den Tests eingebunden.
# Erwartet: log, warn; REPO_DIR.

# arch_lock_value <schlüssel> [<lock-datei>]: Wert aus tools/plantuml/plantuml.lock (nur lesen, nie einlesen)
arch_lock_value() {
  local key="$1" file="${2:-$REPO_DIR/tools/plantuml/plantuml.lock}" line
  while IFS= read -r line || [[ -n $line ]]; do
    [[ $line == "$key="* ]] && { printf '%s\n' "${line#*=}"; return 0; }
  done < "$file"
  return 1
}

# arch_fetch_jar <zielordner>: lädt die festgelegte plantuml.jar (MIT) nach <ziel>/plantuml-mit-<version>.jar,
# prüft SHA-256 und setzt den Link <ziel>/plantuml.jar. Ist die Datei schon da und stimmt die Prüfsumme, passiert nichts.
arch_fetch_jar() {
  local dest="$1" version url sha file tmp
  version="$(arch_lock_value PLANTUML_VERSION || true)"
  url="$(arch_lock_value PLANTUML_URL || true)"
  sha="$(arch_lock_value PLANTUML_SHA256 || true)"
  [[ $version =~ ^[0-9.]+$ && $sha =~ ^[0-9a-f]{64}$ && $url == https://* ]] || { warn "PlantUML: plantuml.lock ungültig"; return 1; }
  file="$dest/plantuml-mit-$version.jar"
  mkdir -p "$dest"
  if [[ -f $file ]] && echo "$sha  $file" | sha256sum -c --quiet - >/dev/null 2>&1; then
    ln -sfn "$(basename "$file")" "$dest/plantuml.jar"
    return 0
  fi
  log "PlantUML $version laden"
  tmp="$(mktemp "$dest/.plantuml-XXXXXX")"
  if ! curl -fsSL --retry 3 -o "$tmp" "$url"; then
    rm -f "$tmp"; warn "PlantUML: Download fehlgeschlagen ($url)"; return 1
  fi
  if ! echo "$sha  $tmp" | sha256sum -c --quiet - >/dev/null 2>&1; then
    rm -f "$tmp"; warn "PlantUML: SHA-256 stimmt nicht, nichts installiert"; return 1
  fi
  chmod 644 "$tmp"
  mv -f "$tmp" "$file"
  ln -sfn "$(basename "$file")" "$dest/plantuml.jar"
  # ältere Versionen entfernen
  local old
  for old in "$dest"/plantuml-mit-*.jar; do
    [[ $old == "$file" ]] || rm -f "$old"
  done
}

# ---------- Host (setup-host.sh, Abschnitt 6a) ----------
# Erwartet zusätzlich: USER_HOME, as_user, SITES_DIR, FRONTDOOR_ENABLED und frontdoor_py (host/lib/frontdoor.sh).

ARCH_UNIT=pocket-architektur.service
ARCH_TIMER=pocket-architektur.timer
ARCH_SITE=architektur
ARCH_PACKAGES=(default-jre-headless graphviz fonts-dejavu-core fontconfig python3-markdown-it)

arch_settings() {
  ARCH_ENABLED="${POCKET_CONCIERGE_ARCHITEKTUR:-1}"
  [[ $ARCH_ENABLED == 0 ]] || ARCH_ENABLED=1
  ARCH_JAR_DIR="${POCKET_ARCHITEKTUR_JAR_DIR:-/usr/local/lib/pocket-concierge/plantuml}"
  ARCH_OUT="$USER_HOME/sites/architektur"
  ARCH_CACHE="$USER_HOME/.cache/pocket-architektur"
}

# arch_site_zone <seitendatei>: Zone einer vorhandenen Seite (Standard public), damit `pocket-site zone` erhalten bleibt
arch_site_zone() {
  local zone=""
  [[ -r $1 ]] && zone="$(sed -n 's/^ZONE=//p' "$1" | tail -1)"
  case $zone in
    public|owner-only|tailnet-only) printf '%s\n' "$zone" ;;
    *) printf 'public\n' ;;
  esac
}

arch_apply() {
  arch_settings
  local file="$SITES_DIR/$ARCH_SITE.conf"
  if [[ $ARCH_ENABLED == 0 ]]; then
    systemctl disable --now "$ARCH_TIMER" >/dev/null 2>&1 || true
    systemctl stop "$ARCH_UNIT" >/dev/null 2>&1 || true
    if [[ -f $file ]] && grep -qx "TARGET=$(readlink -f "$ARCH_OUT" 2>/dev/null || echo "$ARCH_OUT")" "$file"; then
      rm -f "$file"
    fi
    log "Architektur-Seite: aus (POCKET_CONCIERGE_ARCHITEKTUR=0), Pakete bleiben installiert"
    return 0
  fi
  local missing=() pkg
  for pkg in "${ARCH_PACKAGES[@]}"; do
    dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
  done
  if ((${#missing[@]})); then
    log "Architektur-Seite: Pakete ${missing[*]}"
    apt-get install -y -qq --no-install-recommends "${missing[@]}" >/dev/null ||
      { apt-get update -qq && apt-get install -y -qq --no-install-recommends "${missing[@]}" >/dev/null; } ||
      warn "Architektur-Seite: Pakete nicht installiert, Diagramme erscheinen als Quelltext"
  fi
  arch_fetch_jar "$ARCH_JAR_DIR" || warn "Architektur-Seite: plantuml.jar fehlt, Diagramme erscheinen als Quelltext"
  as_user mkdir -p "$ARCH_OUT" "$ARCH_CACHE"
  chmod 755 "$USER_HOME/sites" "$ARCH_OUT"
  if [[ ${FRONTDOOR_ENABLED:-0} == 1 ]]; then
    mkdir -p "$SITES_DIR"
    if frontdoor_py write --name "$ARCH_SITE" --type static --target "$ARCH_OUT" --title "Architektur" \
        --zone "$(arch_site_zone "$file")" --spa 0 --replace; then
      log "Architektur-Seite: /$ARCH_SITE/ angemeldet (Zone $(arch_site_zone "$file"))"
    else
      warn "Architektur-Seite: Anmelden bei der Frontdoor gescheitert (sudo pocket-site check)"
    fi
  fi
  systemctl enable --now "$ARCH_TIMER" >/dev/null 2>&1 || { warn "Architektur-Seite: Timer startet nicht"; return 1; }
  systemctl start --no-block "$ARCH_UNIT" >/dev/null 2>&1 || true
  log "Architektur-Seite: Bau jede Minute bei neuem Commit ($ARCH_TIMER)"
}

# arch_status <repo> <aufruf-präfix…>: Zeile für pocket-status (nichts, wenn aus)
arch_status() {
  local repo="$1"; shift
  [[ ${POCKET_CONCIERGE_ARCHITEKTUR:-1} == 0 ]] && return 0
  local state
  state="$(systemctl is-active "$ARCH_TIMER" 2>/dev/null || true)"
  "$@" env PLANTUML_JAR="${POCKET_ARCHITEKTUR_JAR_DIR:-/usr/local/lib/pocket-concierge/plantuml}/plantuml.jar" \
    "$repo/host/bin/pocket-architektur" status 2>/dev/null | sed "s/\$/, Timer ${state:-unbekannt}/" || true
}
