#!/usr/bin/env bash
# shellcheck disable=SC2034  # out liest check() per eval
# Test für den Host-Teil des Kartenverteilers (Spec 023) mit Attrappen für systemctl und curl:
# Schalter POCKET_CONCIERGE_KARTEN und POCKET_CONCIERGE_KARTEN_PICPAK, Übergabe von pocket-frame-push,
# pocket-card liefert zusätzlich an den Rollen-Socket.
#
#   bash host/tests/test-karten.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

fake="$WORK/fake"
mkdir -p "$fake"
cat > "$fake/systemctl" <<EOS
#!/usr/bin/env bash
echo "\$*" >> "$WORK/systemctl.log"
EOS
chmod +x "$fake/systemctl"
export PATH="$fake:$PATH"

log() { echo "LOG $*" >> "$WORK/log"; }
warn() { echo "WARN $*" >> "$WORK/log"; }
REPO_DIR="$WORK/repo"
mkdir -p "$REPO_DIR/server/.venv/bin"
printf '#!/bin/sh\n' > "$REPO_DIR/server/.venv/bin/python"
chmod +x "$REPO_DIR/server/.venv/bin/python"
# shellcheck source=/dev/null
source "$HERE/../lib/karten.sh"

# Standard: an, PicPak im Schatten, pocket-frame-push bleibt
: > "$WORK/systemctl.log"
unset POCKET_CONCIERGE_KARTEN POCKET_CONCIERGE_KARTEN_PICPAK
karten_apply
check "Standard: Dienst an" "grep -q 'restart pocket-karten.service' '$WORK/systemctl.log'"
check "Standard: frame-push nicht angefasst" "! grep -q 'pocket-frame-push' '$WORK/systemctl.log'"
check "Standard: frame-push gewünscht" "karten_frame_push_wanted"

# upload: frame-push wird abgeschaltet
: > "$WORK/systemctl.log"
POCKET_CONCIERGE_KARTEN_PICPAK=upload karten_apply
check "upload: frame-push aus" "grep -q 'disable --now pocket-frame-push.service' '$WORK/systemctl.log'"
check "upload: frame-push nicht gewünscht" "! POCKET_CONCIERGE_KARTEN_PICPAK=upload karten_frame_push_wanted"
# pull (Spec 039): der Rahmen holt selbst ab, frame-push ebenfalls aus
: > "$WORK/systemctl.log"
POCKET_CONCIERGE_KARTEN_PICPAK=pull karten_apply
check "pull: frame-push aus" "grep -q 'disable --now pocket-frame-push.service' '$WORK/systemctl.log'"
check "pull: frame-push nicht gewünscht" "! POCKET_CONCIERGE_KARTEN_PICPAK=pull karten_frame_push_wanted"
check "pull: Modus pull" "[[ \$(POCKET_CONCIERGE_KARTEN_PICPAK=pull karten_picpak_mode) == pull ]]"
check "Unbekannter Wert gilt als schatten" "[[ \$(POCKET_CONCIERGE_KARTEN_PICPAK=quatsch karten_picpak_mode) == schatten ]]"

# aus
: > "$WORK/systemctl.log"
POCKET_CONCIERGE_KARTEN=0 karten_apply
check "aus: Dienst aus" "grep -q 'disable --now pocket-karten.service' '$WORK/systemctl.log'"
check "aus: frame-push gewünscht, auch mit upload" \
  "POCKET_CONCIERGE_KARTEN=0 POCKET_CONCIERGE_KARTEN_PICPAK=upload karten_frame_push_wanted"
check "aus: frame-push gewünscht, auch mit pull" \
  "POCKET_CONCIERGE_KARTEN=0 POCKET_CONCIERGE_KARTEN_PICPAK=pull karten_frame_push_wanted"

# pocket-card: zusätzlich an den Rollen-Socket
cat > "$fake/curl" <<EOS
#!/usr/bin/env bash
n=\$(ls "$WORK"/curl.* 2>/dev/null | wc -l)
echo "\$*" > "$WORK/curl.\$n"
printf '{"ok":true,"cards":1}\n200'
EOS
chmod +x "$fake/curl"
python3 -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1])" "$WORK/r.sock"
printf 'PDC_CARD_TOKEN=t\nPDC_URL=http://127.0.0.1:8000\n' > "$WORK/card.env"
out="$(echo '{"title":"x"}' | POCKET_CARD_ENV="$WORK/card.env" PKK_ROLE_SOCKET="$WORK/r.sock" \
  "$HERE/../bin/pocket-card" --job j1 --typ heute --vertraulich - 2>&1)"
check "pocket-card: Server angenommen" "[[ \$out == *'Karte angenommen'* ]]"
check "pocket-card: zweiter Aufruf an den Socket" "grep -q -- '--unix-socket $WORK/r.sock' '$WORK/curl.1'"
check "pocket-card: Typ und Vertraulichkeit" "grep -q 'typ=heute' '$WORK/curl.1' && grep -q 'vertraulichkeit=vertraulich' '$WORK/curl.1'"
rm -f "$WORK"/curl.*
echo '{"title":"x"}' | POCKET_CARD_ENV="$WORK/card.env" PKK_ROLE_SOCKET="$WORK/r.sock" \
  "$HERE/../bin/pocket-card" --job j2 --typ eingang --an-geraet gabcdefghij - >/dev/null 2>&1
check "pocket-card: Zielgerät nur an den Kartenverteiler" \
  "grep -q 'an_geraet=gabcdefghij' '$WORK/curl.1' && ! grep -q 'an_geraet' '$WORK/curl.0'"
check "pocket-card: ungültige Geräte-ID" \
  "! echo '{}' | POCKET_CARD_ENV='$WORK/card.env' '$HERE/../bin/pocket-card' --an-geraet '../x' - 2>/dev/null"
check "pocket-card: ungültiger Typ" "! echo '{}' | POCKET_CARD_ENV='$WORK/card.env' '$HERE/../bin/pocket-card' --typ 'A B' - 2>/dev/null"

if ((fails)); then echo "$fails Fehler"; exit 1; fi
echo "Alle Tests bestanden"
