# Implementation Plan: Transkription über den Rechte-Broker

**Branch**: `029-transkription-broker` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

`server/stt.py` bekommt `transcribe_voxtral_broker`: Multipart-Body mit httpx bauen (ohne Senden), in eine temporäre Datei schreiben, `pocket-secret http <zugang> POST <pfad> --data-file … --header "Content-Type: multipart/form-data; boundary=…" -o …` aufrufen, Exit-Code und stderr wie in `framepush.classify` deuten. Der Broker braucht keine Änderung: Die Prüfung ergab, dass `Content-Type` erlaubt ist, der Body als Bytes durchgeht (Grenze 20 MB) und die Antwort mit Content-Type zurückkommt. Ein Ende-zu-Ende-Test sichert das ab. Die Seite `/broker/` bekommt eine Vorlage und ein Häkchen für die Freigabe.

## Constitution Check

- I. Generisch: nur Platzhalter (`mistral`, `dienst:pocket-server` sind Namen des Repos, keine Instanzdaten). ✔
- V. Testbar ohne echte Abhängigkeiten: `pocket-secret` als Attrappe per `PDC_SECRET_CMD`, im Broker-Test echter Rollen-Socket gegen eine lokale Attrappe von Mistral. ✔
- VI. Externe Tools über den Broker; Audio an Drittanbieter nur mit `PDC_STT=voxtral`. ✔
- VII. arc42 im selben Commit. ✔
- Außenwirkung: keine, bis der Nutzer Zugang, Freigabe und Variable setzt.

## Entscheidungen

1. **Dienst und Identität:** pocket-server (`dienst:pocket-server`), weil nur dort transkribiert wird. Verworfen: eigener Transkriptionsdienst mit eigener Unit (mehr Teile, Audio müsste zwischen Diensten wandern; die Aufnahme liegt ohnehin in pocket-server) und pocket-eingang (bekommt nur Text).
2. **Weg über `pocket-secret` (Unterprozess)** wie `pocket-frame-push`, statt den Rollen-Socket in Python direkt anzusprechen: gleicher Code für Exit-Codes, Warten und Fehlertexte, eine Stelle für das Protokoll. Der Unterprozess bleibt in der cgroup von `pocket-server.service`.
3. **Variable statt neuer Provider:** `PDC_VOXTRAL_ZUGANG` an `voxtral` (siehe Spec). Abwärtskompatibel.
4. **Kein Backoff im Server:** Aufnahmen sind Einzelereignisse; Wiederholen über Queue bzw. Nutzer.
5. **Vorlage im Browser, Freigabe als zweiter Aufruf:** keine neue API im Broker; das Häkchen ruft nach dem Speichern `grants` mit `unbefristet` auf.

## Betroffene Dateien

`server/stt.py`, `server/main.py` (`/health`), `server/tests/test_stt_broker.py`, `broker/pocket_broker/static/{index.html,app.js}`, `broker/tests/test_e2e.py`, `broker/tests/test_web.py`, `host/setup-host.sh`, `host/systemd/pocket-server.service` (Kommentar), `docs/anleitung-transkription.md`, `docs/anleitung-broker.md`, `docs/rollen.md`, `docs/poc-setup.md`, `CLAUDE.md`, arc42 5, 6, 7, 8, 9, 11, Devlog.
