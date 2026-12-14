#!/usr/bin/env bash
# Nachgebautes `claude setup-token` für die Tests von Spec 061. Ausgaben wie Version 2.1.346 im Pseudo-Terminal
# (Ink-Oberfläche mit Escape-Folgen, Link auch als OSC-8-Ziel), Token frei erfunden. Kein Netz.
#   FAKE_CLAUDE_LOG: Datei für Umgebung und Argumente (zum Prüfen)
[[ ${1:-} == setup-token ]] || { echo "nur setup-token" >&2; exit 2; }
[[ -t 0 && -t 1 ]] || { echo "Raw mode is not supported" >&2; exit 3; }
if [[ -n ${FAKE_CLAUDE_LOG:-} ]]; then
  { echo "args=$*"; echo "home=$HOME"; echo "config=${CLAUDE_CONFIG_DIR:-}"; env | cut -d= -f1 | sort | tr '\n' ' '; echo; } > "$FAKE_CLAUDE_LOG"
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
