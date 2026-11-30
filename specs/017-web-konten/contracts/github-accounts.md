# Vertrag: Credential-Datei `github-accounts`

Ort: `/etc/pocket-concierge/credentials/pocket-server/github-accounts` (vom Spool, 0600, Dienstnutzer). pocket-server sucht sie neben `PDC_GITHUB_CREDENTIAL_FILE` bzw. in `$CREDENTIALS_DIRECTORY`; `PDC_GITHUB_ACCOUNTS_FILE` überschreibt den Pfad.

```json
{
  "version": 1,
  "updated": 1800000000,
  "accounts": [
    {"id": 4242, "login": "beispiel-eigentuemer", "owner": true, "sites": "*"},
    {"id": 5151, "login": "beispiel-gast", "owner": false, "sites": ["palast"]}
  ]
}
```

- `version` muss 1 sein; `accounts` 1 bis 50 Einträge, IDs eindeutig, positive Ganzzahlen.
- `owner`: genau ein Eintrag sollte `true` sein; fehlt er, gilt der erste Eintrag als Eigentümer, bei mehreren der erste markierte.
- `sites`: `"*"` oder Liste gültiger Seitennamen; `broker` wird ignoriert (nie erlaubt außer für den Eigentümer).
- Datei fehlt: Rückfall auf `PDC_GITHUB_ALLOWED_ID`. Datei kaputt, leer oder für Gruppe/Andere lesbar: GitHub-Anmeldung aus.
