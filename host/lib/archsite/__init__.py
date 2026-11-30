"""Architektur-Seite (Spec 019): statischer Generator für die Repos der Bau-Rollen.

Liest nur committete Stände (HEAD) über git, rendert Specs und arc42 mit markdown-it-py ohne rohes HTML,
Diagramme lokal mit PlantUML (tools/plantuml/pumldoc.py) und schreibt eine statische Seite, die die Frontdoor
unter /architektur/ ausliefert. Keine Netzzugriffe, keine Geheimnisse, keine Pfade des Servers in der Ausgabe.
"""

GENERATOR_VERSION = "2"
