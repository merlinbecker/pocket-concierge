# Vertrag: Triage

## Eingabe (stdin, JSON)

```json
{"heute": "2026-11-30", "art": "text|sprache|chat", "geraet": "web",
 "text": "<maskierter Text, höchstens 2000 Zeichen>",
 "themen": ["allgemein", "…"], "rollen": ["concierge", "…"], "projekte": ["…"]}
```

## Ausgabe (JSON-Schema)

```json
{"type": "object", "additionalProperties": false,
 "required": ["thema", "art", "dringlichkeit", "ziel_rolle", "kurz"],
 "properties": {
  "thema": {"type": "string", "maxLength": 40},
  "projekt": {"type": ["string", "null"], "maxLength": 40},
  "art": {"enum": ["idee", "aufgabe", "termin", "frage"]},
  "dringlichkeit": {"enum": ["normal", "dringend"]},
  "ziel_rolle": {"type": "string", "maxLength": 31},
  "kurz": {"type": "string", "maxLength": 80}}}
```

## Prüfung und Rückfall

- JSON nicht lesbar, kein Objekt, Exit-Code ≠ 0, Zeitüberschreitung → Rückfall ganz: Thema `allgemein`, Art per Regel (`?` am Ende → `frage`; Datum/Uhrzeit/„morgen“/„um“ → `termin`; „Idee“ → `idee`; sonst `aufgabe`), Dringlichkeit per Regel („dringend“, „sofort“, „asap“ → `dringend`), Ziel `concierge`, Kurzfassung = erste 80 Zeichen; `einordnung = rueckfall`.
- Einzelne Felder ungültig → nur dieses Feld per Regel; `einordnung = triage`.
- Thema: zu Slug (`a-z0-9-`, ≤ 40); passt es zu einem bekannten Thema (Slug oder Titel ohne Groß-/Kleinschreibung), wird das bekannte genommen; sonst neu.
- Ziel-Rolle nicht in `POCKET_CONCIERGE_ROLES` → `concierge`.

## Regeln ohne Modell (Interaktion, Nachtrag)

Thema aus `meta.thema` (Thema der Karte) bzw. `erinnerungen` für Nachträge, sonst `allgemein`; Art `aufgabe`; Ziel `concierge`; Kurzfassung aus dem Text; `einordnung = regel`.
