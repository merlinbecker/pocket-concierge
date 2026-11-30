"""Rechte-Broker von Pocket Concierge (Spec 005).

Eigener Dienst unter eigener Kennung vor OpenBao. Bausteine:

- ``store``: SQLite (Geheimnis-Metadaten, Anfragen, Freigaben, Passkeys, Zustand) und verkettetes Protokoll
- ``vault``: OpenBao-Client über den Unix-Socket (KV v2, AppRole, Siegel)
- ``peer``: Erkennung der Rolle bzw. des Dienstes am Socket (SO_PEERCRED und cgroup)
- ``proxy``: stellvertretender HTTP-Request mit Ziel-Bindung, Grenzen und Bereinigung
- ``core``: die Regeln (wer darf was, wann, wie lange)
- ``passkey``: WebAuthn (py_webauthn) für Registrierung und Step-up
- ``web``: Seite ``/broker/`` hinter der Frontdoor (FastAPI)
- ``roleapi``: Rollen-Schnittstelle am Unix-Socket (Standardbibliothek)
- ``serve``: Start beider Sockets und der Hintergrundprüfung
"""

__version__ = "0.1.0"
