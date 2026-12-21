#!/usr/bin/env bash
# Nachgebautes `claude setup-token` für die Tests von Spec 061. Ausgaben wie Version 2.1.346 im Pseudo-Terminal
# (Ink-Oberfläche mit Escape-Folgen, Link auch als OSC-8-Ziel), Token frei erfunden. Kein Netz.
#   FAKE_CLAUDE_LOG: Datei für Umgebung und Argumente (zum Prüfen)
# Spec 062: dazu `claude auth login` wie Version 2.1.353 (schlichte Ausgabe, OSC-8-Link mit Farbe); bei passendem Code
# schreibt es eine erfundene .credentials.json nach $CLAUDE_CONFIG_DIR (Codes: gut#, extra#, abgelaufen#, spaet#, fehler#).
[[ ${1:-} == setup-token || "${1:-} ${2:-}" == "auth login" ]] || { echo "nur setup-token oder auth login" >&2; exit 2; }
[[ -t 0 && -t 1 ]] || { echo "Raw mode is not supported" >&2; exit 3; }
if [[ -n ${FAKE_CLAUDE_LOG:-} ]]; then
  { echo "args=$*"; echo "home=$HOME"; echo "config=${CLAUDE_CONFIG_DIR:-}"; env | cut -d= -f1 | sort | tr '\n' ' '; echo; } > "$FAKE_CLAUDE_LOG"
fi
if [[ $1 == auth ]]; then
  mkdir -p "$CLAUDE_CONFIG_DIR/backups" && echo '{"firstStartTime":"x"}' > "$CLAUDE_CONFIG_DIR/.claude.json"
  url="https://claude.ai/oauth/authorize?code=true&client_id=FAKE&state=Xy12AbCd"
  sleep "${FAKE_CLAUDE_DELAY:-0.2}"
  printf 'Opening browser to sign in\342\200\246\r\nIf the browser didn'"'"'t open, visit:\r\n'
  printf '\033]8;;%s\007\033[94m%s\033[39m\033]8;;\007\r\nPaste code here if prompted > ' "$url" "$url"
  read -r code
  code="${code%$'\r'}"
  now_ms=$(( $(date +%s) * 1000 ))
  ende=$(( now_ms + 30 * 86400000 ))
  extra=""
  case $code in
    gut#*|spaet#*) ;;
    extra#*) extra=',"ANTHROPIC_API_KEY":"sk-ant-api03-boese"' ;;
    abgelaufen#*) ende=$(( now_ms - 1000 )) ;;
    *) printf 'OAuth error: Invalid code. Please make sure the full code was copied\r\n'; exit 1 ;;
  esac
  umask 077
  [[ $code == spaet#* ]] && { printf 'Login successful.\r\n'; sleep 0.5; }
  printf '{"claudeAiOauth":{"accessToken":"sk-ant-oat01-FAKEaccessFAKEaccess0123456789","refreshToken":"sk-ant-ort01-FAKErefreshFAKErefresh0123456789","expiresAt":%s,"refreshTokenExpiresAt":%s,"scopes":["user:inference","user:profile","user:sessions:claude_code"],"subscriptionType":"max","subscriptionTypeSource":"profile","rateLimitTier":"default_claude_max_5x","accountUuid":"00000000-0000-4000-8000-000000000001","organizationUuid":"00000000-0000-4000-8000-000000000002"},"trustedDeviceToken":"FAKEtrustedDEVICEtoken0123456789"%s}\n' \
    $(( now_ms + 8 * 3600000 )) "$ende" "$extra" > "$CLAUDE_CONFIG_DIR/.credentials.json"
  [[ $code == spaet#* ]] || printf 'Login successful.\r\n'
  exit 0
fi
mkdir -p "$CLAUDE_CONFIG_DIR" && echo '{}' > "$HOME/.claude.json"
url="https://claude.ai/oauth/authorize?Xy12AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
printf '\033[?25l\033[1mWelcome\033[1Cto\033[1CClaude\033[1CCode\033[22m\r\n\r\n'
printf 'This\033[1Cwill\033[1Cguide\033[1Cyou\033[1Cthrough\033[1Clong-lived\033[1C(1-year)\033[1Cauth\033[1Ctoken\033[1Csetup.\r\n'
printf '\033]11;?\007\033[>0q'
sleep "${FAKE_CLAUDE_DELAY:-0.2}"
[[ ${FAKE_CLAUDE_MODE:-} == kein-link ]] && { printf 'Something went wrong\r\n'; sleep 1; exit 1; }
printf "Browser didn't open? Use the url below to sign in (c to copy)\r\n\r\n"
printf '\033]8;id=abc;%s\007%s\033]8;;\007\r\n\r\n' "$url" "$url"
printf 'Paste code here if prompted\r\n> '
read -r code
code="${code%$'\r'}"
printf '\033[2K\r\342\234\273 Finishing sign-in\342\200\246\r\n'
sleep 0.2
case $code in
  gut#*)
    printf '\342\234\223 Long-lived authentication token created successfully!\r\n\r\n'
    printf 'Your OAuth token (valid for 1 year):\r\n\r\n'
    printf 'sk-ant-oat01-FAKEfakeFAKEfake0123456789_abcdefghijklmnopqrstuvwxyz-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789AA\r\n\r\n'
    printf 'Store this token securely. You won'"'"'t be able to see it again.\r\n\r\n'
    printf 'Use this token by setting: export CLAUDE_CODE_OAUTH_TOKEN=<token>\r\n'
    sleep 60 ;;
  still#*) sleep 60 ;;
  ende#*) exit 0 ;;
  *)
    printf "\342\234\230 OAuth error: That code wasn't accepted. It may be incomplete, expired, already used, or from an earlier sign-in attempt. Sign in again to get a new code.\r\n\r\n"
    printf 'Press Enter to retry\r\n'
    read -r _ ;;
esac
