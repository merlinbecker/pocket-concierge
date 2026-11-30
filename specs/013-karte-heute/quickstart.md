# Quickstart: Karte „Heute“ prüfen

## Lokal

```bash
pytest -q server/tests && pytest -q tools/tilemap/tests   # getrennt, wie in der CI
python3 tools/tilemap/check.py
node --test server/web/test/render.test.js
python3 tools/tilemap/preview.py assets/tilemap/std-table-16-16.png -o /tmp/std.png   # neue Tiles ansehen
```

## Im Browser

Server lokal mit `PDC_AGENT=echo PDC_ALLOW_LOCAL=1 PDC_CARD_TOKEN=test uvicorn main:app` (in `server/`), dann:

```bash
PDC_CARD_TOKEN=test PDC_URL=http://127.0.0.1:8000 host/bin/pocket-card <<'EOF'
{"v":1,"layout":"day","title":"Heute",
 "day":{"date":"2026-12-02","phase":"mittag","daytype":"arbeit","theme":"Umzug planen",
        "week":[0,2,1,0,3,0,0],
        "events":[{"time":"09:30","s":"Team-Runde"},{"time":"13:00","s":"Mittagessen mit dem Team"},
                  {"time":"Fr 18:00","s":"Konzert"}],
        "todos":[{"id":"t1","s":"Kartons besorgen","done":false},{"id":"t2","s":"Zählerstand ablesen","done":true},
                 {"id":"t3","s":"Nachsendeauftrag stellen","done":false}],
        "more":4}}
EOF
```

Prüfen:

1. Datumsblock schräg, „2“ groß und zentriert, Reiter „MI“, Monat „DEZ“.
2. Wochenleiste: Mittwoch schwarz hinterlegt, Punkte bei Di (2), Mi (1), Fr (3).
3. Rechts: Stempel ARBEIT, Sonnen-Tile (mittag), Thema in bis zu zwei Zeilen.
4. Schraffurband unter dem Kopf.
5. Erster Termin invertiert; lange Texte mit „…“ gekürzt.
6. To-dos mit Kästchen, erledigtes durchgestrichen; erstes To-do mit Rahmen.
7. Fußzeile „+4 weitere“ links, „A Aktionen“ rechts; A, A hakt ab (vorgemerkt), mit Echo kommt die Karte abgehakt zurück.
8. Ergebniskarte (`layout: "day-summary"`, siehe `docs/karten-dsl.md`): Erledigt und Verschoben mit Ziel rechts.
9. Handy hoch und quer: Karte scharf, nichts abgeschnitten.
