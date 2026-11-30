# Contract: `/etc/pocket-concierge/architektur.conf`

Optional. Ohne Datei gilt nur die automatische Entdeckung (Rollen vom Typ `bauen`, Unterordner mit `.git`). Die Datei wird nie von einer Shell eingelesen, nur vom Generator geparst.

```text
# Kommentar
order   <key> <key> …                  # Reihenfolge im Menü; nicht genannte folgen alphabetisch
title   <key> <Titel mit Leerzeichen>  # Anzeigename
exclude <key>                          # nicht anzeigen
repo    <key> <absoluter-pfad>         # zusätzliches Repo außerhalb der Rollen
```

- `<key>`: `[a-z0-9-]{1,64}`. Ungültige Zeilen: Warnung im Journal, Zeile ignoriert.
- `repo`-Pfade müssen ein Git-Checkout sein, lesbar für den Dienst; sonst Warnung.
- Beispiel (nur Platzhalter):

```text
order beispiel-app pocket-concierge
title beispiel-app Beispiel-App
exclude experiment
repo  extern /home/<benutzer>/extern/<repo>
```
