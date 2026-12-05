# shellcheck shell=bash
# Rückbau zurückgenommener Teile auf schon aktualisierten Servern. Von setup-host.sh und den Tests eingebunden.
# Erwartet: log, warn. Jede Funktion ist idempotent und tut nichts, wenn es nichts mehr gibt.
#
# Google Drive nur lesend (Spec 057) wurde am 2026-12-05 zurückgebaut (ersetzt durch die Ablage für Dateien,
# Spec 058). Entfernt werden Dienst und Unit pocket-drived, rclone aus host/lib/drive.sh, der Befehl
# pocket-drive, die ausgelieferte Credential-Datei, die Kennung pocket-drive und das Laufzeitverzeichnis.
# Der Zugang im Tresor des Brokers bleibt, bis der Nutzer ihn auf /broker/ löscht; ausgeliefert wird er nicht mehr.

drive_remnants_cleanup() {
  local units="${POCKET_SYSTEMD_DIR:-/etc/systemd/system}" bin="${POCKET_BIN_DIR:-/usr/local/bin}"
  local rclone_dir="${POCKET_RCLONE_PREFIX:-/usr/local/lib/rclone}"
  local creds="${POCKET_CREDENTIALS_DIR:-/etc/pocket-concierge/credentials}/pocket-drived"
  local run="${POCKET_DRIVE_RUN:-/run/pocket-drive}" unit=pocket-drived.service done=() link
  if [[ -e $units/$unit ]] || systemctl is-active --quiet "$unit" 2>/dev/null; then
    systemctl disable --now "$unit" >/dev/null 2>&1 || true
    rm -f "$units/$unit"
    systemctl daemon-reload >/dev/null 2>&1 || true
    done+=("Dienst $unit")
  fi
  link="$bin/rclone"
  if [[ -L $link && $(readlink "$link") == "$rclone_dir/"* ]]; then
    rm -f "$link"
    done+=("Link $link")
  fi
  if [[ -d $rclone_dir ]]; then
    rm -rf "$rclone_dir"
    done+=("rclone in $rclone_dir")
  fi
  if [[ -L $bin/pocket-drive && $(readlink "$bin/pocket-drive") == */host/bin/pocket-drive ]]; then
    rm -f "$bin/pocket-drive"
    done+=("Befehl pocket-drive")
  fi
  if [[ -e $creds ]]; then
    rm -rf "$creds"
    done+=("Credential-Datei")
  fi
  if [[ -d $run ]]; then
    rm -rf "$run"
    done+=("$run")
  fi
  if id pocket-drive >/dev/null 2>&1; then
    userdel pocket-drive >/dev/null 2>&1 || warn "Rückbau Drive: Kennung pocket-drive nicht entfernt"
    getent group pocket-drive >/dev/null 2>&1 && { groupdel pocket-drive >/dev/null 2>&1 || true; }
    done+=("Kennung pocket-drive")
  fi
  if ((${#done[@]})); then
    local list
    list="$(printf '%s, ' "${done[@]}")"
    log "Rückbau Google Drive (Spec 057): entfernt: ${list%, }. Den Zugang im Tresor auf /broker/ löschen."
  fi
  return 0
}
