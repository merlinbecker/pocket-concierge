# Quickstart: Kartenprofil „picpak-400x300“

## PNG aus einer Datei

```bash
cd server
.venv/bin/python -m pip install -r requirements.txt     # bzw. uv pip install …
cat > /tmp/heute.json <<'EOF'
{"v": 1, "layout": "day",
 "day": {"date": "2026-12-02", "phase": "morgen", "daytype": "arbeit", "theme": "Umzug planen",
         "events": [{"time": "09:30", "s": "Team-Runde"}, {"time": "13:00", "s": "Mittagessen"}],
         "todos": [{"id": "t1", "s": "Kartons besorgen"}, {"id": "t2", "s": "Zählerstand ablesen", "done": true}]}}
EOF
.venv/bin/python picpak.py --card /tmp/heute.json -o /tmp/heute.png
```

## PNG vom laufenden Server

```bash
curl -fsS -H "X-Card-Token: $PDC_CARD_TOKEN" \
  "http://127.0.0.1:8000/internal/render/picpak?key=heute-2026-12-02" -o heute.png
```

Ohne `key` liefert der Endpunkt die Tageskarte von heute.

## Vorschau im Browser

`/concierge/?profile=picpak` öffnen: Karten in 400×300, ohne Aktionen.

## Referenzbilder erneuern

Nach einer gewollten Layout-Änderung:

```bash
server/.venv/bin/python server/picpak.py --update-fixtures
pytest -q server/tests/test_picpak.py && node --test server/web/test/render.test.js
```

Der node-Test zeigt, ob `render.js` dasselbe Bild zeichnet.
