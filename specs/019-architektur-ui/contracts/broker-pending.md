# Contract: Rollen-Schnittstelle `GET /v1/pending`

Neue lesende Route am Unix-Socket `/run/pocket-broker/role.sock` (Spec 005, `broker/pocket_broker/roleapi.py`).

- **Erlaubt** nur für die Identität aus `PKB_PENDING_READERS` (Standard `dienst:pocket-architektur`); sonst 403 `forbidden`.
- **Antwort 200**:

```json
{
  "requests": [{"id": "r-…", "identity": "rolle:<rolle>", "secret": "<name>", "created": "2026-11-30T11:00:00Z"}],
  "priv":     [{"id": "p-…", "identity": "rolle:<rolle>", "action": "<katalog-aktion>", "created": "…"}],
  "sealed": false,
  "locked": false
}
```

- Nur **offene** Anfragen (noch nicht freigegeben oder abgelehnt, nicht abgelaufen).
- **Nie** enthalten: Zweck (`purpose`), Parameter privilegierter Aktionen, Werte, Freigaben, Protokoll.
- Kein Audit-Eintrag je Abruf (jede Minute); ein Eintrag beim ersten Abruf nach Dienststart genügt.
- Tests: `broker/tests/test_roleapi.py` (erlaubt, verboten für `rolle:*`, keine Zweck-Texte in der Antwort).
