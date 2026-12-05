# Implementation Plan: HTTP-Zugang bearbeiten

**Spec**: [spec.md](spec.md) · **Branch**: `056-zugang-bearbeiten`

- `broker/pocket_broker/core.py`: `Broker.update_secret(actor, name, data)` führt die neue Bindung mit der alten zusammen und ruft `put_secret(..., event="geheimnis-geändert")` mit `replace`; Wert nur, wenn gesetzt. `put_secret` nennt im Protokoll die geänderten Felder (`HTTP_FIELDS`), wandelt `ProxyError` in `BrokerError` (400 statt 500). `_check_http`: fehlende Kopfzeile bzw. fehlendes Präfix → alte Werte. Freigaben werden nicht angefasst (Tabelle `grants` hängt am Namen).
- `broker/pocket_broker/web.py`: `POST /broker/api/secrets/{name}/update`, hinter dem bestehenden Tor.
- `static/index.html`, `static/app.js`: Knopf „Bearbeiten“, `httpEdit`/`httpEditMode`, Abbrechen.
- Keine neue Abhängigkeit, kein Schema-Umbau, keine Änderung an `host/`, Rollen-API oder Proxy.

## Verfassungs-Check

Geheimnisse nur schreibend (Prinzip Broker), Protokoll ohne Werte, Tests ohne Netz und ohne echte Keys: erfüllt.
