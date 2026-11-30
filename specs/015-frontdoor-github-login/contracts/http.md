# HTTP-Vertrag: Spec 015

Ergänzt `specs/011-frontdoor/contracts/http.md`. Alle Pfade gehören zur Web-Zone.

| Methode, Pfad | Zone | Antwort |
| --- | --- | --- |
| `GET /auth/methods` | alle | `{"password": bool, "github": bool, "mode": "password"\|"both"\|"github", "github_missing": bool}` |
| `GET /auth/github/start?next=<pfad>` | öffentlich, Tailnet | 302 zu `https://github.com/login/oauth/authorize?client_id=…&redirect_uri=<origin>/auth/github/callback&scope=read:user&state=…&code_challenge=…&code_challenge_method=S256&allow_signup=false`; setzt `__Host-pdc-oauth` (Secure, HttpOnly, SameSite=Lax, Path=/, Max-Age=600). 404, wenn GitHub im Modus nicht aktiv; 429 bei Bremse. |
| `GET /auth/github/callback?code&state` | öffentlich, Tailnet | Erfolg: 200 mit Weiterleitungsseite (Meta-Refresh) zu `next`, neues Sitzungs-Cookie der Zone, Flow-Cookie gelöscht. Fehler: 302 zu `/login?fehler=<grund>` (`abgelaufen`, `konto`, `2fa`, `2fa-fehlt`, `github`, `abgebrochen`, `gesperrt`, `aus`). |
| `GET /auth/emergency?t=<einmalwert>` (Teil B) | Tailnet, lokal | Erfolg: 302 zu `/`, Sitzung 12 h. Öffentlich: 404. Ungültig, benutzt, abgelaufen: 403. |
| `POST /auth/login` | alle | wie Spec 008; im Modus `github` 410 |
| `POST /auth/logout` | alle | wie Spec 008: Sitzung + CSRF-Token + eigene Herkunft |

## Rücksprungziel

`next` muss mit genau einem `/` beginnen, darf kein `\`, keine Steuer- oder Leerzeichen enthalten, nicht mit `/login` oder `/auth/` beginnen und höchstens 512 Zeichen lang sein; sonst `/`.

## Cookies bei einer Adresse

| Name | Zweck | Attribute |
| --- | --- | --- |
| `__Host-pdc-ts` | Sitzung Tailnet | Secure, HttpOnly, SameSite=Strict, Path=/ |
| `__Host-pdc-pub` | Sitzung öffentlich | dito |
| `__Host-pdc-local` | Sitzung lokal (Notzugang über Tunnel, Teil B) | dito |
| `__Host-pdc-oauth` | Anmeldeversuch | Secure, HttpOnly, SameSite=Lax, Path=/, 10 min |

Getrennt nach Namen **und** serverseitig nach Eingang (`entrance`): ein Cookie der anderen Zone wird ignoriert. Die Frontdoor reicht keines davon an Dienste weiter.

## Frontdoor-Zone (Teil B, zurückgestellt)

| `Tailscale-Funnel-Request` | `Tailscale-User-Login` | Zone |
| --- | --- | --- |
| gesetzt | egal | öffentlich |
| fehlt | nicht leer | Tailnet |
| fehlt | fehlt/leer | öffentlich |

Schreibweisen mit `_` wertet nginx nicht aus (`underscores_in_headers off`).
