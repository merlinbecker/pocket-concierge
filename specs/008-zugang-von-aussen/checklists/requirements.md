# Specification Quality Checklist: Zugang von außen zur Web-UI

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-28
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Die Spec nennt Tailscale Funnel/Serve, Cookie-Attribute (HttpOnly, Secure, SameSite=Strict), argon2id/bcrypt, `server.env`, `pocket-web-password` und die Funnel-Ports, weil die koordinierende Bau-Rolle das als Vorgaben gesetzt hat. Das ist bewusst so (wie in Spec 007). Wie die Zonen getrennt werden (eigener Port oder Pfad), bleibt dem Plan überlassen (FR-003, FR-005).
- Tailscale-Angaben sind gegen die KB vom 2026-11-28 geprüft (Funnel, Serve, CLI, HTTPS). Das Verhalten von `Tailscale-Funnel-Request` und `X-Forwarded-For` steht nur im Quellcode, nicht in der KB; deshalb darf die Trennung sich nicht allein darauf stützen (FR-003), und der Plan prüft die Absenderadresse bei Funnel.
- Ändert Spec 007 (FR-005/FR-030 Geräte-Token in der Web-UI, FR-026 Funnel-Verbot). Als Annahmen in den Clarifications festgehalten; der Plan muss beides mit dem Stand der 007-Umsetzung abgleichen.
- Validierung: 1 Durchlauf, alle Punkte erfüllt.
