# Specification Quality Checklist: Härtung H1

- [x] Vorgaben des Nutzers vollständig abgebildet (Allowlist, Admin-Kennung, pocket-update, privilegierte Aktionen, Schalter, Sockets, Restrisiken)
- [x] Jede Anforderung testbar (Host-Test, pytest oder Prüfung per `sudo -l`)
- [x] Annahmen statt Rückfragen festgehalten (A1–A7)
- [x] Mit Schalter 0 keine Verhaltensänderung (FR-001, SC-006)
- [x] Kein Aussperren möglich ohne bestätigte Admin-Kennung (FR-002, SC-002)
- [x] Keine persönlichen Werte (nur Platzhalter)
- [x] arc42-Kapitel benannt
