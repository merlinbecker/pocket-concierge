# Quickstart: Tilemap und Schrift

```bash
# Tests
~/.local/bin/uv run --with pytest pytest -q tools/tilemap/tests
server/.venv/bin/python -m pytest -q server/tests

# Dateien prüfen und ansehen
python3 tools/tilemap/check.py
python3 tools/tilemap/preview.py assets/tilemap/std-table-16-16.png -o /tmp/tiles.png
python3 tools/tilemap/preview.py assets/fonts/pocket-8x16-table-8-16.png -o /tmp/font.png

# Schrift neu erzeugen (Terminus aus den Konsolenschriften)
python3 tools/tilemap/psf2fnt.py /usr/share/consolefonts/Uni2-Terminus16.psf.gz --name pocket-8x16 --out assets/fonts
python3 tools/tilemap/psf2fnt.py /usr/share/consolefonts/Uni2-TerminusBold16.psf.gz --name pocket-8x16-bold --out assets/fonts

# Web-UI lokal
cd server && PDC_TOKEN=x PDC_AGENT=echo PDC_ALLOW_LOCAL=1 uvicorn main:app --port 8000
```

Im Browser: Nach dem Login lädt die Web-UI `/web/gfx/…`; eine geänderte PNG ist nach Neuladen sichtbar (ETag, `no-cache`).
