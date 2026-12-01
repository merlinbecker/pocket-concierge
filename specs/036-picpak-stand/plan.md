# Implementation Plan

Siehe spec.md: Parameter `stamp` in `picpak.footer`/`render_canvas`/`render`/`render_png`; `framepush.stamp_text`; beim Upload neu rendern mit Stempel (ohne Cache), Hash weiter aus dem ungestempelten Bild. Verworfen: Stempel im Hash (stündlicher Upload ohne Inhalt), Uhrzeit der Karte (sagt nichts über das Alter des Bildes auf dem Rahmen).
