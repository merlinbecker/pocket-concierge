#!/usr/bin/env bash
# Test von pocket-site (Spec 011) mit Attrappen für nginx und systemctl in einem Temp-Ordner.
#
#   bash host/tests/test-pocket-site.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE="$HERE/../bin/pocket-site"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
expect() { if [[ $2 == "$3" ]]; then ok "$1"; else fail "$1 (erwartet $3, bekommen $2)"; fi; }
file_absent() { if [[ ! -e $2 ]]; then ok "$1"; else fail "$1"; fi; }
file_present() { if [[ -e $2 ]]; then ok "$1"; else fail "$1"; fi; }
has() { if [[ $2 == *"$3"* ]]; then ok "$1"; else fail "$1 (fehlt: $3)"; fi; }

mkdir -p "$W/bin" "$W/etc" "$W/home/rolle/app/dist" "$W/home/.versteckt/dist" "$W/draussen"
echo '<h1>x</h1>' > "$W/home/rolle/app/dist/index.html"
ln -s "$W/draussen" "$W/home/link-raus"
printf 'POCKET_CONCIERGE_USER=nutzer\nPOCKET_CONCIERGE_ROLES="concierge"\n' > "$W/etc/pocket-concierge.env"

# nginx-Attrappe: -t schlägt fehl, wenn $W/nginx-fail existiert; -V meldet auth_request
cat > "$W/bin/nginx" <<EOF
#!/usr/bin/env bash
case " \$* " in
  *" -V "*) echo "configure arguments: --with-http_auth_request_module" >&2; exit 0 ;;
  *" -t "*) echo "nginx -t \$*" >> "$W/calls"; [[ -e "$W/nginx-fail" ]] && { echo "emerg: kaputt" >&2; exit 1; }; exit 0 ;;
esac
EOF
# systemctl-Attrappe: Frontdoor aktiv, Aufrufe protokollieren
cat > "$W/bin/systemctl" <<EOF
#!/usr/bin/env bash
echo "systemctl \$*" >> "$W/calls"
exit 0
EOF
chmod +x "$W/bin/nginx" "$W/bin/systemctl"

export PATH="$W/bin:$PATH"
export POCKET_CONCIERGE_ENV_FILE="$W/etc/pocket-concierge.env" POCKET_CONCIERGE_HOME="$W/home"
export POCKET_SITES_DIR="$W/etc/sites.d" POCKET_FRONTDOOR_DIR="$W/etc/frontdoor" POCKET_FRONTDOOR_NGINX="$W/bin/nginx"
export POCKET_FRONTDOOR_MIME=/dev/null POCKET_FRONTDOOR_ACCESS_LOG=off

run() { POCKET_SITE_ALLOW_NONROOT=1 bash "$SITE" "$@" > "$W/out" 2>&1; echo $?; }
out() { cat "$W/out"; }

if [[ $EUID -ne 0 ]]; then
  bash "$SITE" list > "$W/out" 2>&1
  expect "ohne root: Abbruch" "$?" 1
  has "ohne root: Hinweis auf sudo" "$(out)" "sudo"
fi

expect "add statisch" "$(run add app --static "$W/home/rolle/app/dist" --title "Meine App" --no-spa)" 0
has "Seitendatei angelegt" "$(cat "$W/etc/sites.d/app.conf")" "SPA=0"
has "Konfiguration erzeugt" "$(cat "$W/etc/frontdoor/nginx.conf")" "location /app/"
has "sites.json erzeugt" "$(cat "$W/etc/frontdoor/sites.json")" '"Meine App"'
has "nginx -t aufgerufen" "$(cat "$W/calls")" "nginx -t"
has "Frontdoor neu geladen" "$(cat "$W/calls")" "systemctl reload pocket-frontdoor.service"

: > "$W/calls"
expect "zweites add ohne --replace: vergeben" "$(run add app --static "$W/home/rolle/app/dist")" 3
expect "add mit --replace" "$(run add app --static "$W/home/rolle/app/dist" --title "Meine App" --no-spa --replace)" 0
expect "gleiche Konfiguration: kein Neuladen" "$(grep -c reload "$W/calls")" 0

expect "add Dienst" "$(run add dienst --upstream http://127.0.0.1:5173 --zone tailnet-only --strip)" 0
has "list zeigt Dienst" "$(run list >/dev/null; out)" "tailnet-only"

# Zone umstellen (Spec 018): nur ZONE ändert sich, Ziel und Typ bleiben
expect "zone: auf public" "$(run zone dienst public)" 0
has "zone: Datei mit ZONE=public" "$(cat "$W/etc/sites.d/dienst.conf")" "ZONE=public"
has "zone: Ziel bleibt" "$(cat "$W/etc/sites.d/dienst.conf")" "TARGET=http://127.0.0.1:5173"
expect "zone: owner-only" "$(run zone dienst owner-only)" 0
has "zone: owner-only in sites.json" "$(cat "$W/etc/frontdoor/sites.json")" '"owner-only"'
expect "zone: ungültig" "$(run zone dienst intern)" 2
expect "zone: unbekannte Seite" "$(run zone gibtsnicht public)" 2
expect "zone: zurück auf tailnet-only" "$(run zone dienst tailnet-only)" 0

before="$(cat "$W/etc/frontdoor/nginx.conf")"
for args in "Gross --static $W/home/rolle/app/dist" "concierge --static $W/home/rolle/app/dist" \
            "x --static /etc" "x --static $W/home/.versteckt/dist" "x --static $W/home/link-raus" \
            "x --static $W/home" "x --upstream http://192.0.2.1:80" "x --upstream http://127.0.0.1:8000" \
            "x --static $W/home/rolle/app/dist --zone intern" "../x --static $W/home/rolle/app/dist" "x"; do
  # shellcheck disable=SC2086  # Argumente absichtlich aufteilen
  expect "ungültig abgelehnt: $args" "$(run add $args)" 2
done
expect "ungültige Angaben ändern nichts" "$(cat "$W/etc/frontdoor/nginx.conf")" "$before"
file_absent "keine Datei für ungültige Seite" "$W/etc/sites.d/x.conf"

touch "$W/nginx-fail"
expect "kaputte Konfiguration: add zurückgenommen" "$(run add neu --static "$W/home/rolle/app/dist")" 4
file_absent "Seitendatei zurückgenommen" "$W/etc/sites.d/neu.conf"
expect "kaputte Konfiguration: alte bleibt" "$(cat "$W/etc/frontdoor/nginx.conf")" "$before"
expect "kaputte Konfiguration: remove zurückgenommen" "$(run remove app)" 4
file_present "Seite nach misslungenem remove noch da" "$W/etc/sites.d/app.conf"
expect "check meldet Fehler" "$(run check)" 1
rm -f "$W/nginx-fail"

expect "check ok" "$(run check)" 0
printf 'NAME=kaputt\nTYPE=static\nTARGET=/etc\n' > "$W/etc/sites.d/kaputt.conf"
expect "check: ungültige Datei" "$(run check)" 1
has "check nennt die Datei" "$(out)" "kaputt.conf"
rm -f "$W/etc/sites.d/kaputt.conf"

expect "remove" "$(run remove dienst)" 0
file_absent "Seitendatei entfernt" "$W/etc/sites.d/dienst.conf"
if grep -q "location /dienst/" "$W/etc/frontdoor/nginx.conf"; then fail "Seite aus Konfiguration entfernt"; else ok "Seite aus Konfiguration entfernt"; fi
expect "remove unbekannt" "$(run remove gibtsnicht)" 2
expect "remove mit Pfad" "$(run remove ../etc)" 2
expect "ohne Befehl" "$(run)" 2

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Prüfungen bestanden.\n'
