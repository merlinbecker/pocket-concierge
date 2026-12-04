"""Headless-Tests für den Tile-Zeichner des Playdate (Spec 042, Paket E).

Lädt tiles.lua, view.lua, inbox.lua, outbox.lua und net.lua in Lua 5.4 (lupa) mit einer
Attrappe der Playdate-API und zeichnet die Golden-Raster aus server/tileraster/tests/golden.
Gezählt und geprüft werden die Tile-Indizes, die gfx.tilemap:setTiles bekommt.
Ohne lupa werden die Lua-Tests übersprungen (pip install lupa); die Grep-Prüfung läuft immer.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "playdate" / "source"
KERN = ROOT / "playdate" / "kern" / "lua"   # Spec 053: Kern der Playdate-Apps


def lua_file(name):
    """Lua-Datei der App (source/) oder des Kerns (kern/lua/), wie import "…" bzw. import "kern/…"."""
    p = SRC / f"{name}.lua"
    return p if p.exists() else KERN / f"{name}.lua"


def lua_files():
    """Alle Lua-Dateien von App und Kern (source/kern ist nur ein Link auf kern/lua)."""
    return sorted(SRC.glob("*.lua")) + sorted(KERN.glob("*.lua"))
GOLDEN = ROOT / "server" / "tileraster" / "tests" / "golden"
POCKET = json.loads((ROOT / "assets" / "tilemap" / "pocket.json").read_text(encoding="utf-8"))
CELLS = POCKET["columns"] * POCKET["rows"]  # 750
N = CELLS + 1

FAKE = r"""
local calls = { setTiles = 0, draw = 0, clear = 0, last = {} }
FAKE = calls
local function image(w, h)
  local im = { w = w, h = h, inverted = false }
  function im:draw() end
  function im:drawScaled() calls.scaled = (calls.scaled or 0) + 1 end
  function im:invertedImage() local c = image(self.w, self.h); c.inverted = true; return c end
  function im:getSize() return self.w, self.h end
  return im
end
local imagetable = {}
function imagetable.new(arg)
  local t = { images = {} }
  if type(arg) == "string" then
    if arg ~= "images/pocket" then return nil, "no file" end
    t.n = CELLS
  else
    t.n = arg
  end
  function t:getLength() return self.n end
  function t:getImage(i) return self.images[i] or image(8, 16) end
  function t:setImage(i, im) self.images[i] = im end
  return t
end
local tilemap = {}
function tilemap.new()
  local m = {}
  function m:setImageTable(t) self.table = t end
  function m:setTiles(data, w)
    calls.setTiles = calls.setTiles + 1
    self.data, self.w = data, w
  end
  function m:draw(x, y)
    calls.draw = calls.draw + 1
    calls.last[#calls.last + 1] = { data = self.data, w = self.w, x = x, y = y, table = self.table }
  end
  return m
end
local store = {}
playdate = {
  graphics = {
    kColorWhite = 1, kColorBlack = 0,
    imagetable = imagetable, tilemap = tilemap,
    image = { new = function(w, h) return image(w, h) end },
    pushContext = function() end, popContext = function() end,
    clear = function() calls.clear = calls.clear + 1 end,
  },
  datastore = {
    read = function(k) return store[k] end,
    write = function(v, k) store[k] = v end,
    delete = function(k) store[k] = nil end,
  },
  getSecondsSinceEpoch = function() return 1000 end,
  getCurrentTimeMilliseconds = function() return 0 end,
}
Config = { pollSeconds = 5 }
"""

GREP_FORBIDDEN = re.compile(r"\b(drawText\w*|fillRect|drawLine|drawRect|fillRoundRect|drawRoundRect)\b")


def test_sc002_no_text_or_shape_calls():
    """SC-002: außer renderer.lua (Rückfall bis Paket G) keine Text- oder Formfunktionen."""
    hits = []
    for f in lua_files():
        if f.name == "renderer.lua":
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("--", 1)[0]
            if GREP_FORBIDDEN.search(code):
                hits.append(f"{f.name}:{n}: {line.strip()}")
    assert hits == []


def test_pdxinfo_version():
    info = (SRC / "pdxinfo").read_text(encoding="utf-8")
    assert re.search(r"^version=0\.7\.0$", info, re.M)   # Spec 049: Opus über den C-Teil
    assert re.search(r"^buildNumber=10$", info, re.M)


@pytest.fixture()
def lua():
    lupa = pytest.importorskip("lupa.lua54")
    rt = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = rt.globals()
    g.CELLS = CELLS

    def to_lua(obj):
        return rt.table_from(obj, recursive=True) if isinstance(obj, (dict, list)) else obj

    def from_lua(v):
        if lupa.lua_type(v) == "table":
            keys = list(v.keys())
            if keys and all(isinstance(k, int) for k in keys) and sorted(keys) == list(range(1, len(keys) + 1)):
                return [from_lua(v[k]) for k in sorted(keys)]
            return {str(k): from_lua(v[k]) for k in keys}
        return v

    rt.execute(FAKE)
    g.json = rt.table_from({
        "decodeFile": lambda path: to_lua(json.loads((ROOT / "assets" / "tilemap" / path).read_text(encoding="utf-8"))),
        "decode": lambda s: to_lua(json.loads(s)),
        "encode": lambda t: json.dumps(from_lua(t)),
    })
    for name in ("kern", "kernsetup", "net", "nettcp", "outbox", "inbox", "tiles", "view"):
        rt.execute(lua_file(name).read_text(encoding="utf-8"))
    assert rt.eval("Tiles.load()") is True
    return Env(rt, from_lua)


class Env:
    """LuaRuntime plus Umwandlung Lua-Tabelle → Python."""

    def __init__(self, rt, from_lua):
        self.rt, self.from_lua = rt, from_lua

    def globals(self):
        return self.rt.globals()

    def table_from(self, *a, **k):
        return self.rt.table_from(*a, **k)


def golden(name):
    return json.loads((GOLDEN / f"{name}-playdate-400x240.json").read_text(encoding="utf-8"))


def receive(lua, envelopes, fmt="tiles-1", **extra):
    body = json.dumps({"cards": envelopes, "next": max([e["id"] for e in envelopes] or [0]), **extra})
    headers = lua.table_from({"x-pdc-format": fmt}) if fmt else None
    return lua.globals().Inbox.receive(body, headers)


def last_draws(lua, k=None):
    last = lua.globals().FAKE.last
    n = len(last)
    return [lua.from_lua(last[i].data) for i in range(1, n + 1)][-(k or n):]


def expect_index(id_):
    cell = id_ & 0x0FFF
    return (N if id_ & 0x1000 else 0) + cell + 1


def test_index_and_inverted_table(lua):
    g = lua.globals()
    assert g.Tiles.index(0) == 1
    assert g.Tiles.index(0x1000) == N + 1
    assert g.Tiles.index(101) == 102
    assert g.Tiles.index(4096 + 101) == N + 102
    assert g.Tiles.index(4095) == 1          # Zelle jenseits der Tabelle bleibt leer
    assert g.Tiles.index(101.0) == 102       # json.decode auf dem Gerät liefert evtl. floats


def test_text_uses_font_glyphs(lua):
    g = lua.globals()
    chars = POCKET["chars"]
    reg, bold = POCKET["fonts"]["regular"], POCKET["fonts"]["bold"]
    ids = lua.from_lua(g.Tiles.text("Aä·?", False))
    assert ids == [reg + chars.index(c) for c in "Aä·?"]
    assert lua.from_lua(g.Tiles.text("é", True)) == [bold + chars.index("e")]
    assert lua.from_lua(g.Tiles.text("☃", False)) == [reg + chars.index("�")]
    assert lua.from_lua(g.Tiles.wrap("eins zwei drei", 9)) == ["eins zwei", "drei"]


def test_day_card_draws_raster_with_focus_and_status(lua):
    g = lua.globals()
    r = golden("heute")
    receive(lua, [{"id": 1, "key": "heute-x", "ansicht": "basis", "r": r}])
    assert g.View.update("bereit") is True
    (data,) = last_draws(lua, 1)
    assert len(data) == r["w"] * r["h"] == 750
    y, x, n = r["st"]
    status = [POCKET["fonts"]["regular"] + POCKET["chars"].index(c) for c in "bereit"]
    f0 = r["f"][0]
    for i, id_ in enumerate(r["t"]):
        cy, cx = divmod(i, r["w"])
        if cy == y and x <= cx < x + n:
            k = cx - x
            id_ = status[k] if k < len(status) else 0
        if cy == f0["y"] and f0["x"] <= cx < f0["x"] + f0["w"]:
            id_ ^= 0x1000
        assert data[i] == expect_index(id_), (cy, cx)
    # unverändert: kein neues Zeichnen
    assert g.View.update("bereit") is False


def test_activate_sends_interaction_and_applies_pending(lua):
    g = lua.globals()
    r = golden("heute")
    receive(lua, [{"id": 7, "key": "heute-x", "ansicht": "basis", "r": r}])
    g.View.step(1)  # zweites To-do
    g.View.activate()
    item = g.Outbox["items"][1]
    assert item.card == 7 and item.a.action == "uncheck" and item.a.item == "t2"
    env = g.View.basis()
    for px, py, pid in r["f"][1]["p"]:
        assert env.r.t[py * r["w"] + px + 1] == pid
    # Fokus läuft um: von 2 zweimal weiter → 1
    g.View.step(1)
    g.View.step(1)
    g.View.activate()
    assert g.Outbox["items"][2].a.item == "t1"


def test_window_choose_sends_and_closes(lua):
    g = lua.globals()
    receive(lua, [
        {"id": 1, "key": "heute-x", "ansicht": "basis", "r": golden("heute")},
        {"id": 2, "key": "frage-1", "job": "j1", "ansicht": "fenster", "r": golden("frage")},
    ])
    g.View.update("")
    base, win = last_draws(lua, 2)
    assert len(win) == 46 * 10
    g.View.step(-1)  # läuft um: letzte Auswahl
    g.View.activate()
    item = g.Outbox["items"][1]
    assert item.a.action == "choose" and item.a.value == "nein" and item.card == 2
    assert g.View.windows()[1] is None
    assert g.Outbox["items"][2] is None   # Spec 045: die Auswahl schließt am Server mit, kein extra „close“


def test_b_closes_window_and_tall_window_scrolls(lua):
    g = lua.globals()
    r = golden("lang")
    receive(lua, [{"id": 3, "key": "lang", "ansicht": "fenster", "r": r}])
    g.View.update("")
    (data,) = last_draws(lua, 1)
    assert len(data) == 46 * 13          # nur sichtbare Zeilen
    for _ in range(r["h"]):
        g.View.step(1)                    # scrollt bis zum Ziel unten
    g.View.update("")
    (data,) = last_draws(lua, 1)
    assert any(i > N for i in data)       # Fokus bzw. Titel invertiert
    assert g.View.close() is True
    assert g.View.windows()[1] is None
    item = g.Outbox["items"][1]           # Spec 045: Schließen geht an den Server, kommt nie wieder
    assert item.a.action == "close" and item.card == 3


def test_old_server_falls_back(lua):
    g = lua.globals()
    receive(lua, [{"id": 1, "title": "x", "elements": []}], fmt=None)
    assert g.Inbox.format == "alt"
    assert g.Inbox.tiles() is False
    assert len(g.Inbox.cards) == 1
    # Server wird neu: Stapel verwerfen und von vorn holen
    receive(lua, [{"id": 2, "key": "k", "ansicht": "basis", "r": golden("heute")}])
    assert g.Inbox.format == "tiles-1" and g.Inbox.since == 0 and len(g.Inbox.cards) == 0


def test_idle_screen_without_cards(lua):
    g = lua.globals()
    g.View.dirty = True
    assert g.View.update("kein Netz") is True
    (data,) = last_draws(lua, 1)
    assert len(data) == 750 and any(i != 1 for i in data)


def test_all_sources_compile(lua):
    for f in lua_files():
        ok = lua.rt.eval("function(src, name) local f, err = load(src, name); return f ~= nil, err end")(
            f.read_text(encoding="utf-8"), f.name)
        assert ok[0] is True, ok[1]


def test_pairing_screen_uses_tiles(lua):
    g = lua.globals()
    lua.rt.execute("playdate.keyboard = { isVisible = function() return false end, left = function() return 200 end }")
    for name in ("settings", "pairing"):
        lua.rt.execute(lua_file(name).read_text(encoding="utf-8"))
    g.Pairing.begin(True)
    g.Pairing.draw()
    (data,) = last_draws(lua, 1)
    assert len(data) == 750
    assert data[0] == N + 1               # Titelzeile invertiert
    n = len(g.FAKE.last)
    g.Pairing.draw()                      # unverändert: nicht neu zeichnen
    assert len(g.FAKE.last) == n


def test_fake_playdate_accepts_golden_envelopes():
    import importlib.util
    loader = importlib.util.spec_from_file_location("fake_playdate", ROOT / "tools" / "fake_playdate.py")
    mod = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(mod)
    for name, ansicht in (("heute", "basis"), ("frage", "fenster"), ("lang", "fenster")):
        mod.check_envelope({"id": 1, "key": name, "ansicht": ansicht, "r": golden(name)})
    with pytest.raises(SystemExit):
        mod.check_envelope({"id": 2, "ansicht": "basis", "r": {"v": 1, "w": 2, "h": 2, "t": [0]}})


def test_bestand_verwirft_geloeschte_karten(lua):
    """Spec 044: Die Antwort trägt den Bestand; Karten, die der Server nicht mehr hat, fliegen raus.
    Ohne Feld (alter Server) bleibt alles."""
    g = lua.globals()
    gone = []
    g.Inbox.onGone = lambda n: gone.append(n)
    receive(lua, [
        {"id": 1, "key": "heute-x", "ansicht": "basis", "r": golden("heute")},
        {"id": 2, "key": "frage-1", "ansicht": "fenster", "r": golden("frage")},
        {"id": 3, "key": "frage-2", "ansicht": "fenster", "r": golden("frage")},
    ])
    assert len(g.Inbox.cards) == 3
    receive(lua, [])                                   # ohne bestand: nichts verworfen
    assert len(g.Inbox.cards) == 3 and gone == []
    receive(lua, [], bestand=[1, 3])
    assert [g.Inbox.cards[i].id for i in range(1, len(g.Inbox.cards) + 1)] == [1, 3] and gone == [1]
    assert g.View.windows()[1].id == 3
    receive(lua, [], bestand=[])
    assert len(g.Inbox.cards) == 0 and g.View.hasCards() is False


def test_410_verwirft_karte_und_auftrag(lua):
    """Spec 044: 410 auf eine Interaktion: Auftrag aus dem Puffer, Karte weg, keine Wiederholung. Andere 4xx
    blockieren den Puffer nicht mehr; Netzfehler (0) und 5xx bleiben im Puffer."""
    g = lua.globals()
    receive(lua, [
        {"id": 1, "key": "heute-x", "ansicht": "basis", "r": golden("heute")},
        {"id": 2, "key": "frage-1", "ansicht": "fenster", "r": golden("frage")},
    ])
    answers = []
    g.Net.request = lambda method, path, body, cb, *a: answers.append(cb)
    g.Outbox.addInteraction(2, lua.table_from({"action": "choose", "value": "ja"}))
    g.Outbox.addInteraction(1, lua.table_from({"action": "check", "item": "t1"}))
    g.Outbox.update()
    answers.pop()(False, 503)                          # Server weg: bleibt
    assert len(g.Outbox["items"]) == 2
    g.Outbox.retryAt = 0
    g.Outbox.update()
    answers.pop()(False, 410)
    assert len(g.Outbox["items"]) == 1 and g.Outbox.info == "Karte nicht mehr aktuell"
    assert [g.Inbox.cards[i].id for i in range(1, len(g.Inbox.cards) + 1)] == [1]
    g.Outbox.update()
    answers.pop()(False, 404)                          # nie zugestellt: nicht endlos wiederholen
    assert len(g.Outbox["items"]) == 0
    assert [g.Inbox.cards[i].id for i in range(1, len(g.Inbox.cards) + 1)] == [1]
