# Contract: sudoers mit H1

`/etc/sudoers.d/60-pocket-agent` (0440 root, erzeugt von `hardening_sudoers_agent`, geprüft mit `visudo -cf`). Platzhalter: `<agent>` = `POCKET_CONCIERGE_USER`, Rollen aus `POCKET_CONCIERGE_ROLES`.

```
Defaults:<agent> env_reset
Defaults:<agent> secure_path="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
Cmnd_Alias POCKET_H1_FIXED = /usr/local/bin/pocket-update "", \
  /usr/local/bin/pocket-status "", \
  /usr/local/bin/pocket-web-password --status, \
  /usr/local/bin/pocket-web-login status, \
  /usr/local/bin/pocket-web-login check, \
  /usr/local/bin/pocket-broker status, \
  /usr/local/bin/pocket-broker status --short, \
  /usr/local/bin/pocket-broker lock, \
  /usr/local/bin/pocket-restart server, \
  /usr/local/bin/pocket-restart watch, \
  /usr/local/bin/pocket-restart frontdoor, \
  /usr/local/bin/pocket-restart role <rolle1>, \
  …
Cmnd_Alias POCKET_H1_WRAPPER = /usr/local/bin/pocket-site
<agent> ALL=(root) NOPASSWD: POCKET_H1_FIXED, POCKET_H1_WRAPPER
```

`/etc/sudoers.d/50-pocket-admin`: `<admin> ALL=(ALL:ALL) NOPASSWD: ALL`.
