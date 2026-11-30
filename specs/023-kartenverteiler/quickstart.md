# Quickstart: Kartenverteiler

Lokal ohne Geräte (Prinzip V). Pfade relativ zum Repo.

## Tests

```bash
python -m pytest -q karten/tests        # Kern, Matrix, Schlüssel, Kopplung, SSE, Abruf, PicPak, Präsenz
python -m pytest -q server/tests        # Weiche in pocket-server (PDC_KARTEN_MODE)
bash host/tests/test-karten.sh          # Unit, pocket-card, Schalter (Attrappen)
```

## Von Hand

```bash
export PKK_DATA=/tmp/pkk PKK_ROLE_SOCKET=/tmp/pkk/rolle.sock PKK_WEB_SOCKET=/tmp/pkk/web.sock
export PKK_SERVER_IDENTITY="nutzer:$(id -u)"     # nur zum Ausprobieren: eigene Shell gilt als pocket-server
(cd karten && python -m pocket_karten.serve) &

# Gerät anlegen (Schlüssel wird einmal gezeigt), Typ einschalten
(cd karten && python -m pocket_karten.cli) geraet add --name Testgeraet --art playdate
(cd karten && python -m pocket_karten.cli) matrix heute <geraet-id> an

# Karte einliefern (Quelle = eigene Shell, also vertraulich)
curl --unix-socket "$PKK_ROLE_SOCKET" -d '{"layout":"day","day":{"todos":[{"id":"t1","s":"Beispiel"}]}}' \
     'http://k/v1/karten?typ=heute'

# Abruf wie pocket-server
curl --unix-socket "$PKK_ROLE_SOCKET" -H 'X-PKK-Schluessel: <schlüssel>' 'http://k/v1/geraet/inbox?since=0'
```

Die Seite `/karten/` gibt es nur hinter der Frontdoor (Zone `owner-only`); lokal mit `curl --unix-socket "$PKK_WEB_SOCKET" -H 'X-PDC-Zone: tailnet' -H 'Tailscale-User-Login: nutzer@example.org' http://k/karten/api/uebersicht`.

## Auf dem Server

Nach `sudo pocket-update`: `pocket-status` zeigt den Kartenverteiler, Bestandsgeräte und PicPak im Schatten. Umschalten (nur durch den Nutzer): `PDC_KARTEN_MODE=karten` in `server.env`, `POCKET_CONCIERGE_KARTEN_PICPAK=upload` in `pocket-concierge.env`, danach `sudo pocket-update`.
