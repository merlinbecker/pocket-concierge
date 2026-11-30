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
  version="$(arch_lock_value PLANTUML_VERSION)" && url="$(arch_lock_value PLANTUML_URL)" &&
    sha="$(arch_lock_value PLANTUML_SHA256)" || { warn "PlantUML: plantuml.lock unvollständig"; return 1; }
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
