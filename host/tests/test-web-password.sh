#!/usr/bin/env bash
# shellcheck disable=SC2034  # out und rc liest check() per eval
# Test für pocket-web-password mit Attrappen für systemctl und curl und einer Kopie von server.env.
# Braucht Python mit argon2-cffi (server/.venv oder POCKET_WEB_PYTHON).
#
#   bash host/tests/test-web-password.sh

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="$HERE/../bin/pocket-web-password"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0
ok() { printf 'ok   %s\n' "$1"; }
fail() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

PY="${POCKET_WEB_PYTHON:-}"
[[ -z $PY && -x $HERE/../../server/.venv/bin/python ]] && PY="$HERE/../../server/.venv/bin/python"
PY="${PY:-python3}"
"$PY" -c 'import argon2' 2>/dev/null || { echo "Python mit argon2-cffi fehlt ($PY)"; exit 1; }
export POCKET_WEB_PYTHON="$PY"

fake="$WORK/fake"
mkdir -p "$fake"
printf '#!/usr/bin/env bash\necho "$*" >> "%s/systemctl"\n' "$WORK" > "$fake/systemctl"
printf '#!/usr/bin/env bash\necho %s\n' \
  "'{\"ok\":true,\"web\":{\"password\":true,\"public\":true,\"sessions\":3,\"locks\":1,\"brake_last_hour\":true}}'" \
  > "$fake/curl"
chmod +x "$fake/systemctl" "$fake/curl"
export PATH="$fake:$PATH"

env_file="$WORK/server.env"
printf '%s\n' '# Konfiguration' 'PDC_TOKEN=bleibt' 'PDC_ALLOWED_LOGINS=nutzer@example.org' \
  '# Passwort der Web-UI' 'PDC_WEB_PASSWORD_HASH=' 'PDC_STT=none' > "$env_file"
export POCKET_CONCIERGE_SERVER_ENV="$env_file" POCKET_CARD_ENV="$WORK/card.env"
unset POCKET_WEB_PASSWORD_ROOT_OK

verify() {  # verify <passwort>: passt der Hash in server.env?
  local h
  h="$(sed -n "s/^PDC_WEB_PASSWORD_HASH='\(.*\)'$/\1/p" "$env_file")"
  printf '%s' "$1" | H="$h" "$PY" -c \
    'import os,sys,argon2; argon2.PasswordHasher().verify(os.environ["H"], sys.stdin.read())' 2>/dev/null
}
shown() { printf '%s\n' "$1" | sed -n 's/^    \([A-Za-z0-9-]\{27\}\)$/\1/p'; }

# 1. ohne root: Abbruch, nichts geändert
if [[ $EUID -ne 0 ]]; then
  before="$(cat "$env_file")"
  out="$("$CMD" 2>&1)"; rc=$?
  check "ohne root: Exit 1" "[[ $rc -eq 1 ]]"
  check "ohne root: Meldung nennt sudo" "[[ \$out == *sudo* ]]"
  check "ohne root: server.env unverändert" "[[ \$(cat \"\$env_file\") == \"\$before\" ]]"
fi
export POCKET_WEB_PASSWORD_ROOT_OK=1

# 2. Zufallspasswort
out="$("$CMD" 2>&1)"; rc=$?
pw="$(shown "$out")"
check "erzeugen: Exit 0" "[[ $rc -eq 0 ]]"
check "erzeugen: Passwort angezeigt (24 Zeichen in vier Gruppen)" "[[ \$pw =~ ^[A-Za-z0-9]{6}(-[A-Za-z0-9]{6}){3}\$ ]]"
check "erzeugen: Hash passt zum Passwort" "verify \"\$pw\""
check "erzeugen: kein Klartext in server.env" "! grep -qF -- \"\$pw\" \"\$env_file\""
check "erzeugen: Zeile an ihrer Stelle ersetzt" "sed -n 5p \"\$env_file\" | grep -q \"^PDC_WEB_PASSWORD_HASH='[\$]argon2id[\$]\""
check "erzeugen: andere Zeilen erhalten" "grep -qx 'PDC_TOKEN=bleibt' \"\$env_file\" && grep -qx 'PDC_STT=none' \"\$env_file\" && grep -qx '# Konfiguration' \"\$env_file\""
check "erzeugen: Sitzungen beendet" "grep -Eq '^PDC_WEB_SESSIONS_NOT_BEFORE=[0-9]+\$' \"\$env_file\""
check "erzeugen: Rechte 600" "[[ \$(stat -c %a \"\$env_file\") == 600 ]]"
check "erzeugen: Dienst neu gestartet" "grep -qx 'try-restart pocket-server.service' \"\$WORK/systemctl\""
first="$pw"

# 3. zweiter Lauf: neues Passwort, je eine Zeile, altes gilt nicht mehr
out="$("$CMD" 2>&1)"
pw="$(shown "$out")"
check "neu setzen: anderes Passwort" "[[ -n \$pw && \$pw != \"\$first\" ]]"
check "neu setzen: altes Passwort ungültig" "! verify \"\$first\""
check "neu setzen: je eine Zeile" "[[ \$(grep -c '^PDC_WEB_PASSWORD_HASH=' \"\$env_file\") -eq 1 && \$(grep -c '^PDC_WEB_SESSIONS_NOT_BEFORE=' \"\$env_file\") -eq 1 ]]"

# 4. eigenes Passwort
before="$(cat "$env_file")"
out="$(printf 'zu-kurz\nzu-kurz\n' | "$CMD" --own 2>&1)"; rc=$?
check "eigenes, zu kurz: Exit 1" "[[ $rc -eq 1 ]]"
check "eigenes, zu kurz: Meldung" "[[ \$out == *'mindestens 20'* ]]"
check "eigenes, zu kurz: nichts geändert" "[[ \$(cat \"\$env_file\") == \"\$before\" ]]"
out="$(printf 'ein-eigenes-langes-passwort\nein-anderes-langes-passwort\n' | "$CMD" --own 2>&1)"; rc=$?
check "eigenes, ungleich: Exit 1" "[[ $rc -eq 1 ]]"
check "eigenes, ungleich: nichts geändert" "[[ \$(cat \"\$env_file\") == \"\$before\" ]]"
own="ein eigenes langes Passwort mit \$ und ' und \\"
out="$(printf '%s\n%s\n' "$own" "$own" | "$CMD" --own 2>&1)"; rc=$?
check "eigenes: Exit 0" "[[ $rc -eq 0 ]]"
check "eigenes: Hash passt (Sonderzeichen)" "verify \"\$own\""
check "eigenes: Ausgabe ohne Passwort" "[[ \$out != *'langes Passwort'* ]]"

# 5. Sitzungen beenden, Sperren aufheben
sed -i 's/^PDC_WEB_SESSIONS_NOT_BEFORE=.*/PDC_WEB_SESSIONS_NOT_BEFORE=1/' "$env_file"
"$CMD" --logout-all >/dev/null 2>&1; rc=$?
check "alle Sitzungen beenden: Exit 0" "[[ $rc -eq 0 ]]"
check "alle Sitzungen beenden: Zeitpunkt neu" "[[ \$(sed -n 's/^PDC_WEB_SESSIONS_NOT_BEFORE=//p' \"\$env_file\") -gt 1 ]]"
"$CMD" --unlock >/dev/null 2>&1; rc=$?
check "Sperren aufheben: Exit 0" "[[ $rc -eq 0 ]] && grep -Eq '^PDC_WEB_UNLOCK_AT=[0-9]+\$' \"\$env_file\""
check "Hash bleibt beim Aufheben" "verify \"\$own\""

# 6. Status
out="$("$CMD" --status 2>&1)"; rc=$?
check "Status: Exit 0" "[[ $rc -eq 0 ]]"
check "Status: Passwort gesetzt" "[[ \$out == *'Passwort:  gesetzt'* ]]"
check "Status: Sitzungen und Sperren" "[[ \$out == *'Sitzungen: 3'* && \$out == *'Sperren:   1 (Gesamtbremse'* ]]"
check "Status: kein Hash in der Ausgabe" "[[ \$out != *argon2* ]]"

# 7. unbekannte Option
"$CMD" --quatsch >/dev/null 2>&1; rc=$?
check "unbekannte Option: Exit 2" "[[ $rc -eq 2 ]]"

# 8. Klartext nirgends
check "kein Klartext in Dateien" "! grep -rqF -- \"\$first\" \"\$WORK\" && ! grep -rqF -- \"\$own\" \"\$WORK\""

if ((fails)); then printf '\n%d Fehler\n' "$fails"; exit 1; fi
printf '\nAlle Tests bestanden.\n'
