"""Kartenprofil picpak-400x300 (Spec 014): Server-Renderer, Referenzbilder, CLI und Endpunkt."""
import io
import json
from pathlib import Path

import pytest
from PIL import Image

import cards
import picpak
from conftest import CARD_TOKEN, local_client, public_client
from test_concierge import send_cards

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "picpak"
NAMES = sorted(p.stem for p in FIXTURES.glob("*.json"))


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def day_card(n_events: int, n_todos: int, more: int = 0) -> dict:
    raw = {"v": 1, "layout": "day",
           "day": {"date": "2026-12-02", "phase": "mittag",
                   "events": [{"time": f"{9 + i}:00", "s": f"Termin {i + 1}"} for i in range(n_events)],
                   "todos": [{"id": f"t{i + 1}", "s": f"Aufgabe {i + 1}"} for i in range(n_todos)],
                   "more": more}}
    return cards.validate_card(raw)


def colors(img: Image.Image) -> set:
    return set(img.convert("RGB").get_flattened_data()) if hasattr(img, "get_flattened_data") \
        else set(img.convert("RGB").getdata())


def black_rows(img: Image.Image, x0: int, x1: int) -> list[int]:
    """Zeilen, in denen zwischen x0 und x1 mindestens ein schwarzes Pixel liegt."""
    px = img.load()
    return [y for y in range(img.height) if any(px[x, y] == 0 for x in range(x0, x1))]


def test_fixtures_exist():
    assert {"heute", "abend", "elemente"} <= set(NAMES)
    for n in NAMES:
        assert (FIXTURES / f"{n}.png").is_file(), n


@pytest.mark.parametrize("name", NAMES)
def test_png_format_size_and_colors(name):
    data = picpak.render_png(load(name))
    img = Image.open(io.BytesIO(data))
    assert img.format == "PNG" and img.size == (400, 300) and img.mode == "1"
    assert colors(img) <= {(0, 0, 0), (255, 255, 255)}
    assert data[24] == 1 and data[25] == 0, "PNG-Kopf: Bittiefe 1, Graustufen"


@pytest.mark.parametrize("name", NAMES)
def test_matches_reference_image(name):
    """Parität: der node-Test vergleicht render.js mit denselben Referenzbildern."""
    got = picpak.render(load(name))
    want = Image.open(FIXTURES / f"{name}.png").convert("1")
    assert got.tobytes() == want.tobytes(), f"{name}: Referenzbild neu? python3 server/picpak.py --update-fixtures"


def test_day_card_has_no_action_hint_and_shows_more():
    """Fußzeile nur „+n weitere“, kein „A Aktionen“: rechts in der Fußzeile bleibt alles weiß."""
    img = picpak.render(day_card(5, 6))
    footer = img.crop((200, 281, 400, 300))
    assert footer.getextrema() == (255, 255), "rechts in der Fußzeile steht nichts"
    assert img.crop((0, 280, 400, 281)).getextrema() == (0, 0), "Trennlinie der Fußzeile"
    assert img.crop((8, 282, 100, 298)).getextrema()[0] == 0, "links „+n weitere“"


def test_day_rows_rule():
    assert picpak.day_rows(5, 6) == (5, 4)
    assert picpak.day_rows(1, 8) == (1, 6)
    assert picpak.day_rows(6, 6) == (6, 3)
    assert picpak.day_rows(0, 6) == (0, 6)
    assert picpak.day_rows(3, 3) == (3, 3)
    assert picpak.day_rows(0, 0) == (0, 0)


def test_day_card_with_more_entries_uses_nine_rows():
    """5 Termine und 6 To-dos: 5 + 4 Zeilen, die letzte To-do-Zeile endet vor der Fußzeile."""
    img = picpak.render(day_card(5, 6))
    # Kästchen der To-dos bei x 6–21: vier Kästchen unter dem Abschnittskopf
    sec2 = 66 + 18 + 5 * 18 + 4
    boxes = img.crop((6, sec2 + 18, 22, 280))
    rows = black_rows(boxes, 0, 16)
    starts = [y for i, y in enumerate(rows) if i == 0 or rows[i - 1] != y - 1]
    assert len(starts) == 4
    # Weniger Einträge: 3 + 3 wie im Web
    img3 = picpak.render(day_card(3, 3))
    assert img3.crop((0, 66 + 18 + 3 * 18 + 4 + 18 + 3 * 18, 400, 280)).getextrema() == (255, 255)


def test_more_counts_hidden_entries():
    c = day_card(6, 6, more=2)
    assert len(c["day"]["events"]) == 6 and len(c["day"]["todos"]) == 6 and c["day"]["more"] == 2
    # 6 + 3 gezeigt, 3 versteckt, plus 2 → „+5 weitere“; Text gegen eine Karte mit genau diesem Text prüfen
    a = picpak.render(c).crop((0, 281, 400, 300))
    probe = picpak.Canvas()
    picpak.footer(probe, "+5 weitere")
    assert a.tobytes() == probe.img.crop((0, 281, 400, 300)).tobytes()


def test_without_card_and_broken_cards():
    assert picpak.render(None).size == (400, 300)
    for card in [{"v": 1, "layout": "day"}, {"v": 1, "layout": "day-summary", "day": "x"},
                 {"v": 1, "layout": "day", "day": {"events": [None, 3, {"s": "ok"}], "todos": "x", "week": "x",
                                                    "cal": {"d": "x", "days": [1.0, None]}}},
                 {"v": 1, "title": None, "elements": [None, {"t": "bar", "value": "x"}, {"t": "icon", "tile": "9"},
                                                      {"t": "list", "items": [3, "a"]}]}]:
        img = picpak.render(card)
        assert img.size == (400, 300) and img.mode == "1"


def test_text_helpers_like_render_js():
    assert picpak.fit("Ein sehr langer Text, der nicht passt", 80, False).endswith("…")
    assert picpak.text_width(picpak.fit("Ein sehr langer Text", 80, False), False) <= 80
    assert picpak.wrap("Umzug gut planen", 108, True, 2) == ["Umzug gut", "planen"]
    assert picpak.bare("*fett* und _x_") == "fett und x"
    assert picpak.js_str(3.0) == "3" and picpak.js_round(2.5) == 3 and picpak.js_round(-0.5) == 0


def test_cli_writes_png(tmp_path, capsys):
    src = tmp_path / "karte.json"
    src.write_text(json.dumps({"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "morgen",
                                                                 "todos": ["Kartons besorgen"]}}), encoding="utf-8")
    out = tmp_path / "karte.png"
    assert picpak.main(["--card", str(src), "-o", str(out)]) == 0
    img = Image.open(out)
    assert img.size == (400, 300) and img.mode == "1"
    assert picpak.main(["--profile", "playdate-400x240", "--card", str(src), "-o", str(out)]) == 2
    assert picpak.main(["--card", str(tmp_path / "fehlt.json"), "-o", str(out)]) == 2
    # kein JSON → Textkarte, trotzdem ein Bild
    src.write_text("einfach nur Text", encoding="utf-8")
    assert picpak.main(["--card", str(src), "-o", str(out)]) == 0


def test_endpoint_local_with_token(server):
    main, c = server()
    raw = {"v": 1, "layout": "day", "day": {"date": "2026-12-02", "phase": "morgen", "todos": ["Kartons"]}}
    assert send_cards(main, "j1", json.dumps(raw)).status_code == 200
    raw["day"]["todos"] = ["Kartons", "Keller"]
    assert send_cards(main, "j2", json.dumps(raw)).status_code == 200
    lc = local_client(main)
    r = lc.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store"
    newest = c.get("/inbox").json()["cards"][-1]
    assert r.headers["x-pdc-card"] == str(newest["id"])
    assert r.content == picpak.render_png({k: v for k, v in newest.items() if k not in ("id", "job", "ts")})
    assert lc.get("/internal/render/picpak-400x300?key=heute-2026-12-02",
                  headers={"X-Card-Token": CARD_TOKEN}).status_code == 200
    assert lc.get("/internal/render/picpak?key=heute-2026-12-03", headers={"X-Card-Token": CARD_TOKEN}).status_code == 404
    assert lc.get("/internal/render/picpak?key=bad key!", headers={"X-Card-Token": CARD_TOKEN}).status_code == 400
    assert lc.get("/internal/render/picpak?key=heute-2026-12-02").status_code == 403
    assert lc.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": "falsch"}).status_code == 403
    assert lc.get("/internal/render/playdate?key=x", headers={"X-Card-Token": CARD_TOKEN}).status_code in (403, 404)


def test_endpoint_never_from_tailnet_or_public(server):
    main, c = server()
    send_cards(main, "j1", json.dumps({"v": 1, "layout": "day", "day": {"date": "2026-12-02"}}))
    # Tailnet (Tailscale-Kopfzeile): /internal/* nie
    r = c.get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 403
    r = public_client(main).get("/internal/render/picpak?key=heute-2026-12-02", headers={"X-Card-Token": CARD_TOKEN})
    assert r.status_code == 404
    r = local_client(main).get("/internal/render/picpak?key=heute-2026-12-02",
                               headers={"X-Card-Token": CARD_TOKEN, "X-Forwarded-For": "203.0.113.9"})
    assert r.status_code == 403
