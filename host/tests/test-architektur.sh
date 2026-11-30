#!/usr/bin/env bash
# Test für die Architektur-Seite (Spec 019) auf dem Host: Units, plantuml.jar laden und prüfen, Ein/Aus in
# setup-host.sh (host/lib/architektur.sh) mit Attrappen für systemctl, apt-get, dpkg, curl und die Frontdoor,
# Zone einer vorhandenen Seite bleibt erhalten. Kein root, kein Netz, kein Java.
#
#   bash host/tests/test-architektur.sh
# Prüfungen stehen in einfachen Anführungszeichen (eval in check), log/warn und Variablen liest architektur.sh.
# shellcheck disable=SC2016,SC2034,SC2317,SC2329

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

svc="$REPO/host/systemd/pocket-architektur.service"
timer="$REPO/host/systemd/pocket-architektur.timer"

# --- Units ---
check "Unit: oneshot als Pocket-Benutzer, Aufruf über host/bin" \
  'grep -qx "Type=oneshot" "$svc" && grep -qx "User=@USER@" "$svc" &&
   grep -qx "ExecStart=@REPO_DIR@/host/bin/pocket-architektur build" "$svc"'
check "Unit: ohne Netz, System schreibgeschützt, Home nur lesend" \
  'grep -qx "PrivateNetwork=yes" "$svc" && grep -qx "ProtectSystem=strict" "$svc" &&
   grep -qx "ProtectHome=read-only" "$svc" && grep -qx "NoNewPrivileges=yes" "$svc"'
check "Unit: schreibt nur Ausgabe und Cache" \
  '[[ $(grep -c "^ReadWritePaths=" "$svc") == 1 ]] &&
   grep -qx "ReadWritePaths=-@USER_HOME@/sites/architektur -@USER_HOME@/.cache/pocket-architektur" "$svc"'
check "Unit: Jar aus /usr/local/lib, kein Token" \
  'grep -qx "Environment=PLANTUML_JAR=/usr/local/lib/pocket-concierge/plantuml/plantuml.jar" "$svc" &&
   ! grep -qiE "token|secret|bearer" "$svc"'
check "Timer: jede Minute" 'grep -qx "OnCalendar=\*:\*:20" "$timer" && grep -qx "WantedBy=timers.target" "$timer"'
check "setup-host.sh: Abschnitt 6a vor der Frontdoor" \
  'a=$(grep -n "^arch_apply" "$REPO/host/setup-host.sh" | cut -d: -f1); f=$(grep -n "^  setup_frontdoor$" "$REPO/host/setup-host.sh" | cut -d: -f1);
   [[ -n $a && -n $f && $a -lt $f ]]'

if command -v systemd-analyze >/dev/null 2>&1; then
  mkdir -p "$W/units"
  for u in "$svc" "$timer"; do
    sed -e "s|@REPO_DIR@|$REPO|g" -e "s|@USER_HOME@|$W|g" -e "s|@USER@|$(id -un)|g" "$u" > "$W/units/$(basename "$u")"
  done
  out="$(SYSTEMD_LOG_LEVEL=err systemd-analyze verify --man=no "$W/units/pocket-architektur.service" "$W/units/pocket-architektur.timer" 2>&1 |
         grep -v 'is not executable\|No such file\|pocket-concierge.env' || true)"
  if [[ -z $out ]]; then ok "systemd-analyze verify"; else fail "systemd-analyze verify: $out"; fi
fi

# --- Attrappen ---
mkdir -p "$W/bin"
for t in systemctl apt-get; do
  cat > "$W/bin/$t" <<FAKE
#!/usr/bin/env bash
echo "$t \$*" >> "$W/calls"
exit 0
FAKE
done
cat > "$W/bin/dpkg" <<FAKE
#!/usr/bin/env bash
# alle Pakete fehlen, außer graphviz
[[ \$2 == graphviz ]]
FAKE
cat > "$W/bin/curl" <<FAKE
#!/usr/bin/env bash
echo "curl \$*" >> "$W/calls"
out=""; while ((\$#)); do [[ \$1 == -o ]] && out="\$2"; shift; done
printf '%s' "\${FAKE_JAR_CONTENT:-jar}" > "\$out"
FAKE
chmod +x "$W/bin/"*
export PATH="$W/bin:$PATH"

# Lock-Datei mit der Prüfsumme des Attrappen-Inhalts
mkdir -p "$W/repo/tools/plantuml"
sum="$(printf 'jar' | sha256sum | cut -d' ' -f1)"
printf 'PLANTUML_VERSION=1.2026.10\nPLANTUML_URL=https://example.org/plantuml.jar\nPLANTUML_SHA256=%s\n' "$sum" \
  > "$W/repo/tools/plantuml/plantuml.lock"

run() {   # run <POCKET_CONCIERGE_ARCHITEKTUR> [FRONTDOOR_ENABLED]
  : > "$W/calls"
  (
    log() { printf 'LOG %s\n' "$*"; }
    warn() { printf 'WARN %s\n' "$*"; }
    as_user() { "$@"; }
    frontdoor_py() { echo "frontdoor_py $*" >> "$W/calls"; printf 'ZONE=%s\n' "$(sed -n 's/.*--zone \([a-z-]*\).*/\1/p' <<< "$*")" > "$SITES_DIR/architektur.conf"; }
    REPO_DIR="$W/repo" USER_HOME="$W/home" SITES_DIR="$W/sites.d" FRONTDOOR_ENABLED="${2:-1}"
    POCKET_CONCIERGE_ARCHITEKTUR="$1" POCKET_ARCHITEKTUR_JAR_DIR="$W/jar"
    # shellcheck source=/dev/null
    source "$REPO/host/lib/architektur.sh"
    arch_apply
  ) > "$W/out" 2>&1
}

mkdir -p "$W/home" "$W/sites.d"
run ""
check "Standard an: Pakete ohne Recommends, nur fehlende" \
  'grep -q "apt-get install -y -qq --no-install-recommends default-jre-headless fonts-dejavu-core fontconfig python3-markdown-it" "$W/calls" &&
   ! grep -q "apt-get.* graphviz" "$W/calls"'
check "Jar geladen, Prüfsumme stimmt, Link plantuml.jar" \
  '[[ -f $W/jar/plantuml-mit-1.2026.10.jar && $(readlink "$W/jar/plantuml.jar") == plantuml-mit-1.2026.10.jar ]]'
check "Ausgabe- und Cache-Ordner angelegt" '[[ -d $W/home/sites/architektur && -d $W/home/.cache/pocket-architektur ]]'
check "Seite /architektur/ statisch, ohne SPA, Zone public" \
  'grep -q "frontdoor_py write --name architektur --type static --target $W/home/sites/architektur --title Architektur --zone public --spa 0 --replace" "$W/calls"'
check "Timer an und erster Bau angestoßen" \
  'grep -qx "systemctl enable --now pocket-architektur.timer" "$W/calls" && grep -qx "systemctl start --no-block pocket-architektur.service" "$W/calls"'

printf 'ZONE=owner-only\n' > "$W/sites.d/architektur.conf"
run 1
check "Zweiter Lauf: Jar nicht neu geladen" '! grep -q "^curl" "$W/calls"'
check "Mit pocket-site gesetzte Zone bleibt erhalten" 'grep -q -- "--zone owner-only" "$W/calls"'

run 1 0
check "Ohne Frontdoor: keine Seite, Timer trotzdem" '! grep -q frontdoor_py "$W/calls" && grep -q "enable --now pocket-architektur.timer" "$W/calls"'

printf 'TARGET=%s\n' "$(readlink -f "$W/home/sites/architektur")" > "$W/sites.d/architektur.conf"
run 0
check "Aus: Timer ab, eigene Seite entfernt, keine Pakete" \
  'grep -qx "systemctl disable --now pocket-architektur.timer" "$W/calls" && [[ ! -e $W/sites.d/architektur.conf ]] &&
   ! grep -q apt-get "$W/calls" && grep -q "aus (POCKET_CONCIERGE_ARCHITEKTUR=0)" "$W/out"'

rm -rf "$W/jar"
export FAKE_JAR_CONTENT=manipuliert
run 1
check "Falsche Prüfsumme: nichts installiert, Warnung, Seite trotzdem" \
  '[[ ! -e $W/jar/plantuml.jar ]] && ! ls "$W/jar"/plantuml-mit-* >/dev/null 2>&1 && grep -q "SHA-256 stimmt nicht" "$W/out" &&
   grep -q "frontdoor_py write" "$W/calls"'
unset FAKE_JAR_CONTENT

# --- pocket-architektur (Aufruf über den Wrapper) ---
if python3 -c "import markdown_it" 2>/dev/null; then
  mkdir -p "$W/roles/bau/app/docs/arc42"
  git -C "$W/roles/bau/app" init -q -b main
  printf '# 1. Einführung\n\nHallo\n' > "$W/roles/bau/app/docs/arc42/01-einfuehrung.md"
  git -C "$W/roles/bau/app" add -A
  git -C "$W/roles/bau/app" -c user.name=t -c user.email=t@example.org commit -q -m init
  out="$(env -i PATH="$PATH" HOME="$W/home" POCKET_CONCIERGE_ROLES=bau POCKET_CONCIERGE_ROLE_TYPES=bau=bauen \
    POCKET_ARCHITEKTUR_ROLES_DIR="$W/roles" POCKET_ARCHITEKTUR_OUT="$W/home/sites/architektur" \
    POCKET_ARCHITEKTUR_CONF="$W/fehlt" POCKET_ARCHITEKTUR_BROKER_STATUS="$W/fehlt" \
    bash "$REPO/host/bin/pocket-architektur" build 2>&1)"
  check "pocket-architektur build über den Wrapper" \
    '[[ $out == *"gebaut: 1 Repos"* && -f $W/home/sites/architektur/r/app/arc42/01-einfuehrung.html ]]'
  check "pocket-architektur status" \
    '[[ $(env -i PATH="$PATH" HOME="$W/home" bash "$REPO/host/bin/pocket-architektur" status) == "Architektur: /architektur/ zuletzt gebaut"* ]]'
else
  echo "skip pocket-architektur build (markdown-it-py fehlt)"
fi

if ((fails == 0)); then echo "Alle Prüfungen bestanden."; else echo "$fails Prüfung(en) fehlgeschlagen."; exit 1; fi
