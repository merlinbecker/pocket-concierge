#!/usr/bin/env bash
# Test für pocket-remind und die Zeile in pocket-status, mit Attrappen für pocket-inbox,
# pocket-card, systemctl und die Uhr (POCKET_REMIND_NOW). Braucht keinen Server, kein Modell, kein root.
#
#   bash host/tests/test-remind.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HERE/../bin"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

home="$WORK/home"
fake="$WORK/fake"
calls="$WORK/calls"
state="$home/.local/state/pocket-concierge"
dir="$state/reminders"
mkdir -p "$home/roles/concierge/inbox" "$state" "$fake"

cat > "$WORK/env" <<EOF
POCKET_CONCIERGE_USER=$(id -un)
POCKET_CONCIERGE_ROLES="concierge"
EOF
: > "$WORK/remind.env"

# pocket-inbox: Aufruf und Text protokollieren; scheitert, wenn inbox-fails existiert
cat > "$fake/pocket-inbox" <<EOF
#!/usr/bin/env bash
[[ -f "$WORK/inbox-fails" ]] && exit 1
n=\$(find "$WORK" -maxdepth 1 -name 'task-*' | wc -l)
echo "pocket-inbox \$*" >> "$calls"
if [[ \${*: -1} == - ]]; then cat > "$WORK/task-\$n"; else echo "\${*: -1}" > "$WORK/task-\$n"; fi
echo "$home/roles/concierge/inbox/x.md"
EOF
# pocket-card: Karte protokollieren; scheitert, wenn card-fails existiert (Server nicht erreichbar)
cat > "$fake/pocket-card" <<EOF
#!/usr/bin/env bash
[[ -f "$WORK/card-fails" ]] && { echo "Server nicht erreichbar" >&2; exit 1; }
echo "pocket-card \$*" >> "$calls"
cat >> "$WORK/cards"; echo >> "$WORK/cards"
echo "Karte angenommen (1)"
EOF
cat > "$fake/systemctl" <<'EOF'
#!/usr/bin/env bash
case $1 in is-active) exit 3 ;; show) echo "n/a" ;; esac
EOF
chmod +x "$fake"/*
ln -s "$BIN/pocket-remind" "$fake/pocket-remind"
ln -s "$BIN/pocket-maintenance" "$fake/pocket-maintenance"

export PATH="$fake:$PATH"
export POCKET_CONCIERGE_ENV_FILE="$WORK/env" POCKET_CONCIERGE_REMIND_ENV="$WORK/remind.env" POCKET_CONCIERGE_HOME="$home"
unset POCKET_CONCIERGE_TZ POCKET_CONCIERGE_REMIND_GRACE POCKET_REMIND_NOW

pr() { "$BIN/pocket-remind" "$@" > "$WORK/out" 2> "$WORK/err"; }
at() { TZ=Europe/Berlin date -d "$1" +%s; }        # Ortszeit → Epoch
tick() { POCKET_REMIND_NOW="$1" "$BIN/pocket-remind" tick > "$WORK/log" 2>&1; }
answer() { POCKET_REMIND_NOW="$1" "$BIN/pocket-remind" answer "$2" > "$WORK/out" 2>&1; }
js() { jq -r "$2" "$dir/$1.json"; }
tasks() { find "$WORK" -maxdepth 1 -name 'task-*' | wc -l; }
reset() { rm -rf "$dir" "$WORK"/task-* "$WORK/cards" "$WORK/inbox-fails" "$WORK/card-fails" "$state/paused-until"; : > "$calls"; : > "$WORK/remind.env"; }

# Feste Zeiten in der Zukunft (relative Angaben bezieht date auf die echte Uhr)
Y=2031
T9="$Y-06-03 09:00"            # Dienstag

echo "## Anlegen und Verwalten (US 1)"
reset
pr add "$T9" "Werkstatt anrufen"
check "Kennung und Ortszeit zurück" "grep -qx 'r1 Di 03.06.$Y 09:00 Werkstatt anrufen' '$WORK/out'"
check "Datei mit eindeutigem Zeitpunkt" "[[ \$(js r1 .due) == $(at "$T9") && \$(js r1 .state) == scheduled ]]"
check "atomar: keine temporären Dateien" "[[ -z \$(find '$dir' -name '.*.tmp') ]]"
pr add "tomorrow 09:00" "Morgen"; check "relativ: tomorrow 09:00" "grep -q '^r2 .* 09:00 Morgen$' '$WORK/out'"
pr add "+2 hours" "Gleich"; check "relativ: +2 hours" "[[ \$(( \$(js r3 .due) - \$(date +%s) )) -gt 7000 ]]"
past_hm="$(TZ=Europe/Berlin date -d '-1 hour' +%H:%M)"
pr add "$past_hm" "Uhrzeit"
check "reine Uhrzeit, heute vorbei: morgen" "[[ \$(js r4 .due) -gt \$(date +%s) && \$(TZ=Europe/Berlin date -d @\$(js r4 .due) +%H:%M) == '$past_hm' ]]"
snapshot() { find "$dir" -type f -name 'r*.json' -exec md5sum {} + | sort; }
before="$(snapshot)"
pr add "2000-01-01 10:00" "alt"; check "vergangen abgelehnt (Exit 2)" "[[ \$? -eq 2 ]] && grep -q Vergangenheit '$WORK/err'"
pr add "kein datum" "x"; check "unlesbar abgelehnt (Exit 2)" "[[ \$? -eq 2 ]] && grep -q 'nicht lesbar' '$WORK/err'"
pr add "$T9"; check "ohne Text abgelehnt (Exit 2)" "[[ \$? -eq 2 ]]"
pr move r1 "2000-01-01 10:00"; rc=$?; check "verschieben in die Vergangenheit abgelehnt" "[[ $rc -eq 2 && \$(js r1 .due) == $(at "$T9") ]]"
after="$(snapshot)"
check "abgelehnte Aufrufe ändern nichts" "[[ '$after' == '$before' && -n '$before' ]]"
pr list
check "Liste: Kennung, Ortszeit, Zustand, Text" "grep -Eq '^r1 +Di 03.06.$Y 09:00  geplant  Werkstatt anrufen$' '$WORK/out'"
pr move r1 "$Y-06-04 18:30"; check "verschieben" "grep -q '^r1 Mi 04.06.$Y 18:30' '$WORK/out' && [[ \$(js r1 .due) == $(at "$Y-06-04 18:30") && \$(js r1 .hm) == 18:30 ]]"
pr delete r2; check "löschen" "[[ ! -e '$dir/r2.json' ]] && grep -q 'r2 gelöscht' '$WORK/out'"
pr delete r2; check "unbekannte Kennung (Exit 3)" "[[ \$? -eq 3 ]]"
pr move "../x" "$T9"; check "ungültige Kennung (Exit 2)" "[[ \$? -eq 2 ]]"
pr add "$Y-03-30 02:30" "Lücke"
check "Sommerzeit-Lücke: um die Lücke später (03:30)" "grep -q '^r5 So 30.03.$Y 03:30 Lücke' '$WORK/out'"
echo 'POCKET_CONCIERGE_TZ=Mars/Olympus' > "$WORK/remind.env"
pr list; check "ungültige Zeitzone: Meldung und Standard" "grep -q 'Zeitzone .Mars/Olympus. ungültig' '$WORK/err' && grep -q 'Di 03.06\\|Mi 04.06' '$WORK/out'"
echo 'POCKET_CONCIERGE_TZ=UTC' > "$WORK/remind.env"
pr list; check "andere Zeitzone wirkt auf die Anzeige" "grep -q '^r1 .*16:30' '$WORK/out'"

echo "## Zustellung über den Concierge (US 2)"
reset
pr add "$T9" "Werkstatt anrufen"
pr add "$T9" "Reifen bestellen"
pr add "$Y-06-03 10:00" "Später"
tick "$(( $(at "$T9") - 30 ))"; check "vor dem Termin: nichts" "[[ \$(tasks) -eq 0 ]]"
tick "$(( $(at "$T9") + 20 ))"
check "genau ein Auftrag für beide fälligen" "[[ \$(tasks) -eq 1 ]] && grep -q 'r1 .*Werkstatt anrufen.*,' '$WORK/task-0' && grep -q 'r2 .*Reifen bestellen.*,' '$WORK/task-0' && ! grep -q 'r3' '$WORK/task-0'"
check "Auftrag dringend, an den Concierge" "grep -q -- '--to concierge --from concierge --priority dringend' '$calls'"
check "Auftrag: geplante Ortszeit und fertige Karte" "grep -q 'geplant Di 03.06.$Y 09:00, Vorkommen 1' '$WORK/task-0' && grep -q '\"key\":\"remind-r1\"' '$WORK/task-0' && grep -q 'remind:r1:1:1h' '$WORK/task-0'"
sed -n '/^\[/p' "$WORK/task-0" > "$WORK/card.json"
check "Karte im Auftrag ist gültiges JSON mit drei Vorlagen" "[[ \$(jq '.[0].choices | map(.label) | join(\",\")' -r '$WORK/card.json') == 'Erledigt,In 1 Stunde,Morgen' ]]"
check "nicht verspätet" "! grep -q verspätet '$WORK/task-0'"
check "Zustand zugestellt" "[[ \$(js r1 .state) == due && \$(js r1 .n) == 1 && \$(js r3 .state) == scheduled ]]"
check "Protokoll ohne Text" "grep -q 'r1 zugestellt' '$WORK/log' && ! grep -q 'Werkstatt' '$WORK/log'"
tick "$(( $(at "$T9") + 80 ))"; check "zweiter Lauf: kein zweiter Auftrag" "[[ \$(tasks) -eq 1 ]]"
pr ack r1; check "ack: übernommen" "[[ \$(js r1 .state) == acked ]]"
answer "$(( $(at "$T9") + 300 ))" "remind:r1:1:1h"
check "In 1 Stunde: eine Stunde nach der Antwort" "[[ \$(js r1 .due) == $(( $(at "$T9") + 3900 )) && \$(js r1 .state) == scheduled ]] && grep -q 'Neu um' '$WORK/out'"
answer "$(( $(at "$T9") + 301 ))" "remind:r1:1:1h"; rc=$?
check "doppelte Antwort wirkt nur einmal (Exit 3)" "[[ $rc -eq 3 && \$(js r1 .due) == $(( $(at "$T9") + 3900 )) ]] && grep -q 'gibt es nicht mehr' '$WORK/out'"
answer "$(( $(at "$T9") + 400 ))" "remind:r2:1:tomorrow"
check "Morgen: Folgetag zur geplanten Ortszeit" "[[ \$(js r2 .due) == $(at "$Y-06-04 09:00") ]]"
tick "$(( $(at "$T9") + 3960 ))"
check "verschobene Erinnerung kommt erneut, Vorkommen 2" "[[ \$(tasks) -eq 2 ]] && grep -q 'remind:r1:2:done' '$WORK/task-1'"
answer "$(( $(at "$T9") + 4000 ))" "remind:r1:1:done"; check "alte Karte (Vorkommen 1) wirkt nicht" "[[ \$? -eq 3 && -e '$dir/r1.json' ]]"
answer "$(( $(at "$T9") + 4000 ))" "remind:r1:2:done"; check "Erledigt: geschlossen" "[[ \$? -eq 0 && ! -e '$dir/r1.json' ]]"
answer "$(( $(at "$T9") + 4001 ))" "remind:r1:2:done"; check "Antwort auf Erledigtes: Hinweis, Exit 3" "[[ \$? -eq 3 ]] && grep -q 'gibt es nicht mehr' '$WORK/out'"
answer 0 "remind:r1:2:löschen"; check "ungültige Antwort (Exit 2)" "[[ \$? -eq 2 ]]"

reset
pr add "$T9" "Ausfall"
touch "$WORK/inbox-fails"
tick "$(( $(at "$T9") + 20 ))"; check "Inbox nicht beschreibbar: bleibt geplant" "[[ \$(js r1 .state) == scheduled ]] && grep -q 'neuer Versuch' '$WORK/log'"
rm "$WORK/inbox-fails"
tick "$(( $(at "$T9") + 3 * 3600 ))"
check "nach Ausfall: nachgeholt, als verspätet mit ursprünglichem Zeitpunkt" "[[ \$(tasks) -eq 1 ]] && grep -q 'geplant Di 03.06.$Y 09:00, Vorkommen 1, verspätet' '$WORK/task-0' && grep -q '_verspätet_' '$WORK/task-0'"

echo "## Rückfallkarte ohne Modell (US 3)"
reset
pr add "$T9" "Pause"
echo "$(( $(at "$T9") + 3600 ))" > "$state/paused-until"
tick "$(( $(at "$T9") + 20 ))"
check "Quota-Pause: Auftrag und sofort Rückfallkarte" "[[ \$(tasks) -eq 1 ]] && grep -q 'pocket-card --job remind-r1 -' '$calls' && [[ \$(js r1 .state) == fallback ]]"
check "Rückfallkarte mit Schlüssel, Text, Zeit und Vorlagen" "jq -e 'select(.key==\"remind-r1\" and .elements[1].s==\"Pause\" and .elements[2].val==\"Di 03.06. 09:00\" and (.choices|length)==3)' '$WORK/cards' >/dev/null"
check "Protokoll: Rückfall ohne Text" "grep -q 'r1: Rückfallkarte zugestellt (Quota-Pause)' '$WORK/log' && ! grep -q 'Pause\"' '$WORK/log'"
tick "$(( $(at "$T9") + 80 ))"; check "keine zweite Rückfallkarte" "[[ \$(grep -c 'pocket-card' '$calls') -eq 1 ]]"
answer "$(( $(at "$T9") + 100 ))" "remind:r1:1:1h"; check "Antwort auf Rückfallkarte wirkt" "[[ \$(js r1 .state) == scheduled ]]"
pr list; check "list zeigt Rückfall nicht mehr nach Antwort" "! grep -q Rückfall '$WORK/out'"

reset
pr add "$T9" "Frist"
tick "$(( $(at "$T9") + 20 ))"
tick "$(( $(at "$T9") + 9 * 60 ))"; check "ohne Pause: vor der Frist keine Rückfallkarte" "! grep -q pocket-card '$calls'"
pr list; check "list zeigt zugestellt" "grep -q zugestellt '$WORK/out'"
touch "$WORK/card-fails"
tick "$(( $(at "$T9") + 11 * 60 ))"; check "Server nicht erreichbar: bleibt fällig" "[[ \$(js r1 .state) == due ]] && grep -q 'nicht angenommen' '$WORK/log'"
rm "$WORK/card-fails"
tick "$(( $(at "$T9") + 12 * 60 ))"; check "nächster Lauf: Rückfallkarte zugestellt" "[[ \$(js r1 .state) == fallback ]]"
pr list; check "list zeigt Rückfall" "grep -q Rückfall '$WORK/out'"
pr ack r1; check "ack nach Rückfall: Hinweis" "grep -q 'nicht erneut erinnern' '$WORK/out' && [[ \$(js r1 .state) == fallback ]]"

reset
pr add "$T9" "Übernommen"
tick "$(( $(at "$T9") + 20 ))"
pr ack r1
tick "$(( $(at "$T9") + 30 * 60 ))"; check "übernommen: keine Rückfallkarte" "! grep -q pocket-card '$calls'"

reset
echo 'POCKET_CONCIERGE_REMIND_GRACE=2' > "$WORK/remind.env"
pr add "$T9" "Kurz"
tick "$(( $(at "$T9") + 20 ))"
tick "$(( $(at "$T9") + 150 ))"; check "Frist einstellbar" "grep -q 'pocket-card --job remind-r1' '$calls'"

reset
for i in 1 2 3 4 5 6 7; do pr add "$T9" "Viele $i"; done
echo "$(( $(at "$T9") + 3600 ))" > "$state/paused-until"
tick "$(( $(at "$T9") + 20 ))"
check "viele gleichzeitig: ein Auftrag, zwei Kartenblöcke" "[[ \$(tasks) -eq 1 && \$(grep -c \"^pocket-card <<'KARTE'\" '$WORK/task-0') -eq 2 ]]"
check "höchstens fünf Rückfallkarten je Lauf" "[[ \$(grep -c pocket-card '$calls') -eq 5 ]] && grep -q 'nächsten Lauf: r6 r7' '$WORK/log'"
tick "$(( $(at "$T9") + 80 ))"; check "Rest im nächsten Lauf" "[[ \$(grep -c pocket-card '$calls') -eq 7 ]]"

echo "## Wiederholungen (US 4)"
reset
pr add --repeat daily "$Y-03-29 08:00" "Tabletten"     # Samstag vor der Umstellung auf Sommerzeit
check "tägliche Erinnerung angelegt" "grep -q '(täglich)' '$WORK/out'"
tick "$(( $(at "$Y-03-29 08:00") + 10 ))"
check "nach Zustellung: nächstes Vorkommen am Folgetag 08:00 Ortszeit (über die Umstellung)" "[[ \$(js r1 .next) == $(at "$Y-03-30 08:00") && \$(TZ=Europe/Berlin date -d @\$(js r1 .next) +%H:%M) == 08:00 ]]"
pr list; check "list zeigt nächstes Vorkommen" "grep -q 'täglich, nächste So 30.03.$Y 08:00' '$WORK/out'"
tick "$(( $(at "$Y-03-30 08:00") + 10 ))"
check "unbeantwortet: nächstes Vorkommen kommt trotzdem" "[[ \$(tasks) -eq 2 && \$(js r1 .n) == 2 ]] && grep -q 'geplant So 30.03.$Y 08:00' '$WORK/task-1'"
answer "$(( $(at "$Y-03-30 08:00") + 60 ))" "remind:r1:2:done"
check "Erledigt: nur dieses Vorkommen, nächstes bleibt geplant" "[[ \$(js r1 .state) == scheduled && \$(js r1 .due) == $(at "$Y-03-31 08:00") ]]"
answer "$(( $(at "$Y-03-31 08:00") - 60 ))" "remind:r1:2:done"; check "Antwort auf altes Vorkommen wirkt nicht" "[[ \$? -eq 3 ]]"
tick "$(( $(at "$Y-03-31 08:00") + 10 ))"
answer "$(( $(at "$Y-03-31 08:00") + 60 ))" "remind:r1:3:tomorrow"
check "Morgen verschiebt nur das aktuelle Vorkommen" "[[ \$(js r1 .due) == $(at "$Y-04-01 08:00") ]]"
tick "$(( $(at "$Y-04-01 08:00") + 10 ))"
check "danach wieder regulär (kein doppeltes Vorkommen)" "[[ \$(js r1 .next) == $(at "$Y-04-02 08:00") ]]"
pr delete r1
tick "$(( $(at "$Y-04-02 08:00") + 10 ))"; check "gelöscht: kein weiteres Vorkommen" "[[ \$(tasks) -eq 4 ]]"

reset
pr add --repeat weekdays "$Y-06-06 07:30" "Werktags"      # Freitag
tick "$(( $(at "$Y-06-06 07:30") + 10 ))"
check "werktags: Freitag → Montag" "[[ \$(js r1 .next) == $(at "$Y-06-09 07:30") ]]"
pr add --repeat weekdays "$Y-06-07 07:30" "Wochenende"    # Samstag
check "werktags ab Samstag: erster Termin Montag" "[[ \$(js r2 .due) == $(at "$Y-06-09 07:30") ]]"
pr add --repeat weekly "$Y-06-02 19:00" "Müll"            # Montag
check "wöchentlich: Wochentag des ersten Termins" "grep -q 'wöchentlich (Mo)' '$WORK/out'"
tick "$(( $(at "$Y-06-02 19:00") + 10 ))"
check "wöchentlich: nächster Montag" "[[ \$(js r3 .next) == $(at "$Y-06-09 19:00") ]]"
pr add --repeat monthly "$T9" "x"; check "unbekannte Regel abgelehnt" "[[ \$? -eq 2 ]]"
pr add "$T9" "Option" "danach" --ref "Ref" --repeat weekly
check "Optionen auch nach dem Text" "[[ \$(js r4 .text) == 'Option danach' && \$(js r4 .ref) == Ref && \$(js r4 .repeat) == weekly ]]"

echo "## Überblick (US 5)"
reset
pr summary; check "Status ohne Erinnerungen" "grep -qx 'Erinnerungen: keine' '$WORK/out'"
pr add "$T9" "Geheimer Text"
pr add "$Y-06-03 08:00" "Noch geheimer"
pr add "$Y-07-01 08:00" "Drei"
tick "$(( $(at "$Y-06-03 08:00") + 10 ))"
POCKET_REMIND_NOW="$(( $(at "$Y-06-03 08:00") + 10 ))" "$BIN/pocket-status" > "$WORK/out" 2>&1
check "pocket-status: Anzahl, zugestellt, nächster Termin" "grep -qx 'Erinnerungen: 3 offen (1 zugestellt), nächste Di 03.06.$Y 09:00' '$WORK/out'"
check "pocket-status ohne Texte" "! grep -q 'geheim' '$WORK/out'"
"$BIN/pocket-maintenance" nightly > /dev/null 2>&1
check "Nachtwartung nennt den Abgleich der Erinnerungen" "grep -q 'pocket-remind list' '$WORK/task-1'"

echo "## Interne Erinnerung (Spec 038)"
reset
pr add --repeat daily --intern "$Y-06-03 18:30" "Abendkarte fällig"
check "Ausgabe nennt intern" "grep -qx 'r1 Di 03.06.$Y 18:30 Abendkarte fällig (täglich, intern)' '$WORK/out'"
check "Datei markiert intern" "[[ \$(js r1 .intern) == true ]]"
pr add "$Y-06-03 18:30" "Normal"
tick "$(at "$Y-06-03 18:30")"
check "zwei Aufträge: intern und dringend getrennt" "[[ \$(tasks) == 2 ]]"
check "interner Auftrag normal, nicht dringend" "grep -c -- '--priority dringend' '$calls' | grep -qx 1"
check "interner Auftrag ohne Kartenvorlage" "grep -q 'Abendkarte fällig' '$WORK/task-0' && ! grep -q 'pocket-card' '$WORK/task-0'"
check "intern gilt sofort als zugestellt" "[[ \$(js r1 .state) == acked && \$(js r1 .next) == $(at "$Y-06-04 18:30") ]]"
tick "$(at "$Y-06-03 19:00")"
check "intern: keine Rückfallkarte nach der Frist" "! grep -q 'remind-r1' '$calls'"
check "normal: Rückfallkarte nach der Frist" "grep -q 'remind-r2' '$calls'"
pr list
check "Liste nennt intern" "grep -q 'Abendkarte fällig  \\[täglich, intern' '$WORK/out'"
tick "$(at "$Y-06-04 18:31")"
check "Wiederholung am Folgetag" "[[ \$(js r1 .n) == 2 && \$(js r1 .state) == acked ]]"

echo
if ((fails)); then echo "$fails Test(s) fehlgeschlagen"; exit 1; fi
echo "Alle Tests grün"
