# Research: Frontdoor-Anmeldung über GitHub und ein Eingang auf 443

Grundlage für [spec.md](spec.md). Quellen am Ende, abgerufen am 2026-11-30.

## 1. Funnel und Serve auf Port 443

### Was Tailscale vorgibt

- **Funnel-Ports:** nur **443, 8443 und 10000**. Funnel spricht nur TLS; HTTPS ohne Portangabe heißt Port 443. **Port 80 geht nicht.** Voraussetzungen: MagicDNS, HTTPS-Zertifikate, Knoten-Attribut `funnel` in der Tailnet-Richtlinie (KB „Funnel“).
- **Serve und Funnel auf demselben Port:** Ein Port hat genau eine Serve-Konfiguration. Wurde er zuletzt mit `funnel` eingerichtet, ist er „vollständig öffentlich“, und **derselbe Handler** beantwortet dann Anfragen aus dem Internet (über das Funnel-Relay) **und** aus dem Tailnet (direkt). Zwei verschiedene Ziele auf 443 gibt es nicht.
- **Kopfzeilen** (Quellcode `ipn/ipnlocal/serve.go`, Funktion `addTailscaleIdentityHeaders`, Stand v1.104.7):
  - Zuerst **löscht** `tailscaled` eingehende `Tailscale-User-Login`, `Tailscale-User-Name`, `Tailscale-User-Profile-Pic`, `Tailscale-Funnel-Request` und `Tailscale-Headers-Info`, und zwar **auch in Schreibweisen mit Unterstrich** (`delHeaderVariants`, Kommentar: sonst könnten Clients die Kopfzeilen fälschen).
  - Kommt die Verbindung über Funnel, setzt es **nur** `Tailscale-Funnel-Request: ?1` und keine Identität.
  - Kommt sie aus dem Tailnet von einem Gerät mit Benutzer, setzt es `Tailscale-User-Login`, `-Name`, `-Profile-Pic`. Getaggte Geräte bekommen keine Identität.
  - `X-Forwarded-For` setzt es auf die Absenderadresse (bei Funnel die des Clients im Internet), `X-Forwarded-Proto: https`.
  - Die KB „Serve“ bestätigt: Identitätskopfzeilen nur für Tailnet-Verkehr, nicht für Funnel und nicht für getaggte Geräte; eingehende Kopfzeilen dieser Namen entfernt Serve „to avoid header spoofing“. `Tailscale-Funnel-Request` steht nur im Quellcode, nicht in der KB.

### Kann ein Angreifer von außen fälschen?

Nein, solange die Anfrage über `tailscaled` kommt: Alle fünf Kopfzeilen werden gelöscht und neu gesetzt, und ein Client aus dem Internet erreicht den Server nur über das Funnel-Relay. Er kann weder die Funnel-Kennung entfernen (sie wird gesetzt) noch eine Identität einschleusen (wird gelöscht). Ein Tailnet-Gerät kann `Tailscale-Funnel-Request` nicht unterdrücken, braucht es aber auch nicht.

**Grenze:** Ein Prozess auf dem Server selbst kann die Frontdoor an `127.0.0.1` direkt ansprechen und jede Kopfzeile setzen. Das gilt heute schon (Spec 011) und betrifft nur Prozesse, die ohnehin lokal laufen (Rollen, H0 bis H1, Spec 005/016). Eine Tailnet-Sitzung braucht dann trotzdem noch die GitHub-Anmeldung.

### Zonen-Erkennung in nginx (Entwurf)

```nginx
# Zone allein aus Kopfzeilen von tailscaled; im Zweifel öffentlich
map "$http_tailscale_funnel_request|$http_tailscale_user_login" $pdc_zone {
    default      public;
    "~^\|.+"     tailnet;    # keine Funnel-Kennung, Login nicht leer
}
map $pdc_zone $pdc_backend { public 127.0.0.1:8001; tailnet 127.0.0.1:8000; }
```

- Ein Listener (`127.0.0.1:8080`), ein `server`-Block; Zone als Variable statt zweier Server-Blöcke. Für die öffentliche Zone: Geräte-API, `/internal/`, `/health`, Seiten „nur Tailnet“ per `if ($pdc_zone = public) { return 404; }` bzw. eigene `location` mit dieser Prüfung; Identitätskopfzeilen beim Weiterreichen leer setzen (`proxy_set_header Tailscale-User-Login "";`).
- pocket-server bekommt die Zone wie bisher über den Socket-Port (8001 öffentlich, 8000 Tailnet, Spec 008); seine eigene Prüfung (`entrance_of`: Port, dann `Tailscale-Funnel-Request`, dann `X-PDC-Zone`) bleibt als zweite Linie.
- `underscores_in_headers` bleibt aus (nginx-Standard), damit `Tailscale_User_Login` gar nicht erst als Variable ankommt.
- Fail-safe: Fehlt die Identität (getaggtes Gerät, Fehlkonfiguration, Rückfall ohne Frontdoor), ist die Zone öffentlich: weniger erreichbar, nie mehr.

### Alternativen

| Variante | Bewertung |
| --- | --- |
| **Ein Handler auf 443, Zone aus Kopfzeilen (empfohlen)** | Eine Adresse für alles, keine Ports in URLs, eine Rückruf-URL. Trennung so stark wie die Kopfzeilen von `tailscaled`, die nachweislich nicht von außen fälschbar sind. |
| Tailnet auf zweitem Port (z. B. 8443 nur Serve), Funnel auf 443 | Bringt keine stärkere Trennung: Auch Tailnet-Geräte, die 443 aufrufen, landen im gemeinsamen Handler; die Zone muss also ohnehin aus Kopfzeilen kommen. Zusätzlich zwei Adressen und zwei Rückruf-URLs. Nur sinnvoll, wenn Tailnet-Seiten eine eigene Herkunft (Cookies, Origin) bekommen sollen. |
| Tailscale Services (eigener MagicDNS-Name `svc:…` mit eigener virtueller IP nur fürs Tailnet) | Echte zweite Herkunft und Trennung auf Netzebene. Aber: Service muss in der Admin-Konsole angelegt und per Grants freigegeben werden, der Host wird Service-Proxy; Funnel für Services ist nicht dokumentiert. Mehr Einrichtung, zwei Adressen. Später denkbar, falls getrennte Herkünfte gewünscht sind (offene Frage aus Spec 011). |

## 2. OAuth App oder GitHub App

| Kriterium | OAuth App | GitHub App |
| --- | --- | --- |
| Rückruf-URLs | bis zu 10 (Doku „Creating an OAuth app“, Stand 2026) | bis zu 10 |
| Regeln für `redirect_uri` | Host (ohne Subdomain) **und Port** müssen exakt passen, Pfad darf ein Unterpfad sein; Beispiel: `https://example.com:8080/path` passt **nicht** zu `https://example.com/path`. Ausnahme nur für Loopback. | gleich |
| Ablaufende Tokens | Option „Expire user access tokens“, standardmäßig an | „Expire user authorization tokens“, empfohlen an (8 h, Refresh 6 Monate) |
| PKCE | ja, nur `S256` | ja, nur `S256` |
| Rechte | Scopes; für ID genügt kein Scope, für die private Antwort mit 2FA-Feld `read:user` | keine Scopes, feine Rechte; `GET /user` braucht keine Berechtigung (in der Liste „Permissions required for GitHub Apps“ nicht aufgeführt) |
| `two_factor_authentication` in `GET /user` | **dokumentiert**: private Antwort für Tokens mit `read:user` oder `user` | **nicht dokumentiert**; die Doku knüpft die private Antwort an Scopes, die es bei GitHub Apps nicht gibt |
| Installation | entfällt | für reine Anmeldung nicht nötig („An app does not need to be installed in order for a user to authorize the app“) |
| Token widerrufen | `DELETE /applications/{client_id}/token` (Basic-Auth mit Client-ID und Secret), gilt für beide | gleich |

**Port-Frage:** Mit zwei Eingängen (443 und 8443) hätte eine OAuth App früher (eine Rückruf-URL) nicht gereicht, weil der Port exakt passen muss. Inzwischen erlauben beide App-Typen 10 Rückruf-URLs, und mit Funnel auf 443 gibt es ohnehin nur noch **eine** Rückruf-URL: `https://<maschine>.<tailnet>.ts.net/auth/github/callback`.

**Empfehlung: OAuth App mit `read:user`.** Ausschlaggebend ist die 2FA-Prüfung: Nur dort ist das Feld dokumentiert. `read:user` ist nur lesend; das Token wird nach einer Sekunde widerrufen, ablaufende Tokens bleiben trotzdem an. Die breitere Scope `user` (Profil schreiben) ist nicht nötig. Eine GitHub App wäre feiner (gar keine Rechte), bleibt aber Rückfall, falls GitHub die Scopes für OAuth Apps einschränkt; der Code-Unterschied ist klein (kein `scope`-Parameter).

**2FA ehrlich eingeordnet:** Das Feld sagt, dass 2FA **eingerichtet** ist, nicht, dass sie bei dieser Anmeldung benutzt wurde. GitHub verlangt 2FA seit 2023 von allen, die Code beitragen. Der zweite Faktor für heikle Aktionen bleibt der Passkey im Broker.

## 3. Ablauf und Schutzmaßnahmen

- **`state`**: zufällig, serverseitig gespeichert, an ein Cookie des Browsers gebunden; GitHub: „If the states don't match, … abort the process.“
- **PKCE**: `code_challenge` = Base64url(SHA-256(Verifier)), 43 Zeichen, `S256`; `code_verifier` beim Token-Tausch.
- **Cookie für den Ablauf**: `SameSite=Lax`, weil der Rückruf eine Top-Level-Navigation von github.com ist (mit `Strict` käme das Cookie nicht mit); Sitzungscookie danach weiter `Strict`.
- **Token sofort verwerfen**: nach `GET /user` `DELETE /applications/{client_id}/token`. Nicht `…/grant`, das würde die Autorisierung löschen und GitHub bei jeder Anmeldung erneut um Zustimmung fragen lassen.
- **Sitzungsablauf**: absolut 7 Tage (Vorschlag), weil ein neuer Login mit GitHub-Sitzung nur ein Klick ist; Widerruf aller Sitzungen per CLI.
- **`redirect_uri` fest**: aus der Server-Konfiguration, nie aus `Host` (Schutz gegen Host-Header-Tricks).
- **Kein Webhook, keine Device Flow**: nicht nötig, also aus.

## 4. Bootstrap der Zugangsdaten

- Datei `/etc/pocket-concierge/github-oauth.env`, root, 0600, mit `PDC_GITHUB_CLIENT_ID`, `PDC_GITHUB_CLIENT_SECRET`, `PDC_GITHUB_ALLOWED_ID`.
- Anlegen per SSH: `sudo install -m 600 -o root -g root /dev/null /etc/pocket-concierge/github-oauth.env`, dann `sudoedit` (behält Eigentümer und Rechte). Hinweis: `sudoedit` bearbeitet eine Kopie im temporären Verzeichnis unter der eigenen Kennung und löscht sie danach.
- An pocket-server per `LoadCredential=github-oauth:/etc/pocket-concierge/github-oauth.env`; der Dienst liest `$CREDENTIALS_DIRECTORY/github-oauth`. Vorteil gegenüber `EnvironmentFile=`: Die Werte stehen nicht in der Umgebung des Prozesses (`/proc/<pid>/environ`) und nicht in `systemctl show`. Grenze: Die Rollen-Kennung liest das Credential-Verzeichnis eines Dienstes unter derselben Kennung (H0); echte Trennung erst, wenn pocket-server eine eigene Kennung bekommt (Spec 016).
- Konto-ID: `https://api.github.com/users/<login>` liefert öffentlich das Feld `id`.

## 5. Notzugang

| Variante | Bewertung |
| --- | --- |
| Passwort weiter, aber nur lokaler Eingang (SSH-Tunnel zu `127.0.0.1:8000`) | Ein Geheimnis mehr zu pflegen; `__Host-`-Cookies mit `Secure` auf `http://127.0.0.1` gehen nicht in allen Browsern zuverlässig. |
| **Einmal-Link vom Terminal (empfohlen)** | Kein dauerhaftes Geheimnis; wer root am Server ist, kommt ohnehin hinein. Gültig im Tailnet (Identität und Allowlist wie immer) und lokal, nie öffentlich. Nach H1 kann ihn nur noch der Mensch mit Admin-Kennung erzeugen. |
| Kein Notzugang | Bei Ausfall von GitHub nur noch Remote Control (ADR 13) und SSH; zu hart. |

## 6. Quellen

- GitHub, „Authorizing OAuth apps“ (Web-Flow, `redirect_uri`-Regeln, PKCE, `state`, Ablauf): <https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps>
- GitHub, „Creating an OAuth app“ (Klickpfad, Felder, bis zu 10 Rückruf-URLs, „Expire user access tokens“): <https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app>
- GitHub, „Scopes for OAuth apps“ (`read:user`, `user`): <https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps>
- GitHub REST, „Get the authenticated user“ (private Antwort mit `two_factor_authentication` bei `read:user` oder `user`): <https://docs.github.com/en/rest/users/users?apiVersion=2022-11-28#get-the-authenticated-user>
- GitHub REST, „Delete an app token“ / „Delete an app authorization“: <https://docs.github.com/en/rest/apps/oauth-applications?apiVersion=2022-11-28#delete-an-app-token>
- GitHub, „About the user authorization callback URL“ (GitHub App, bis zu 10): <https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-user-authorization-callback-url>
- GitHub, „Registering a GitHub App“ (Felder, Webhook „Active“, „Only on this account“): <https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app>
- GitHub, „Generating a user access token for a GitHub App“ (Scopes ignoriert, 8 h, PKCE): <https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app>
- GitHub, „Authenticating with a GitHub App on behalf of a user“ (keine Installation nötig): <https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user>
- GitHub REST, „Permissions required for GitHub Apps“ (`GET /user` nicht aufgeführt): <https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps?apiVersion=2022-11-28>
- GitHub-Blog, 2FA-Pflicht ab 13. März 2023: <https://github.blog/news-insights/product-news/raising-the-bar-for-software-security-github-2fa-begins-march-13/>
- Tailscale KB „Funnel“ (Ports 443, 8443, 10000; Serve und Funnel auf einem Port): <https://tailscale.com/kb/1223/funnel>
- Tailscale KB „Serve“ (Identitätskopfzeilen, Entfernen eingehender Kopfzeilen): <https://tailscale.com/kb/1312/serve>
- Tailscale-Quellcode, `ipn/ipnlocal/serve.go` (`addTailscaleIdentityHeaders`, `delHeaderVariants`, `addProxyForwardedHeaders`), Release v1.104.7: <https://github.com/tailscale/tailscale/blob/main/ipn/ipnlocal/serve.go>
- Tailscale Services: <https://tailscale.com/kb/1552/tailscale-services>
- nginx `underscores_in_headers`: <https://nginx.org/en/docs/http/ngx_http_core_module.html#underscores_in_headers>
