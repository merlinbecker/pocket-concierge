# Vertrag: Host (Dienste, Dateien, Befehle)

## Dienste

| Unit | Nutzer | Zweck |
| --- | --- | --- |
| `openbao.service` | openbao (+ Gruppe pocket-broker) | Tresor, `/run/openbao/openbao.sock` (0660, Gruppe pocket-broker), kein Netz |
| `pocket-broker.service` | pocket-broker | Broker, `/run/pocket-broker/{role,web}.sock`, `ImportCredential=pocket-broker.openbao-approle` |
| `pocket-broker-spool.path` → `.service` | root | Hinweise an den Concierge, Credential-Dateien |

## `pocket-broker`

```text
pocket-broker status [--short]
sudo pocket-broker lock | seal | passkey-reset | reset-vault --yes | spool
```

## Schalter (`/etc/pocket-concierge/pocket-concierge.env`)

| Variable | Standard | Wirkung |
| --- | --- | --- |
| `POCKET_CONCIERGE_BROKER` | 1 | 0: Dienste aus, `/broker/` weg, Daten bleiben |
| `POCKET_OPENBAO_VERSION` / `POCKET_OPENBAO_SHA256` | 2.7.3 / im Repo | andere Version nur mit SHA-256 |
| `POCKET_CONCIERGE_BROKER_SETUP_MODE` | 1 | 0: erster Passkey nicht über die Seite |
| `POCKET_CONCIERGE_BROKER_DELIVER` | pocket-server | Dienste für Credential-Dateien |
| `POCKET_CONCIERGE_BROKER_CONCIERGE` | concierge | Empfänger der Hinweise |

## Credential-Datei für Systemdienste (Spec 015 Teil B)

`/etc/pocket-concierge/credentials/pocket-server/github-oauth`, Dienstnutzer, 0600:

```text
# Vom Rechte-Broker geliefert (Spec 005). Nicht von Hand ändern, Änderung auf /broker/.
PDC_GITHUB_ALLOWED_ID=<zahl>
PDC_GITHUB_CLIENT_ID=<id>
PDC_GITHUB_CLIENT_SECRET=<secret>
```

Teil B setzt `PDC_GITHUB_CREDENTIAL_FILE` auf diesen Pfad (`FileCredentialSource(strict=True)` prüft Modus und Eigentümer und liest bei Änderung neu).
