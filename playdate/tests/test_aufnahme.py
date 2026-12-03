"""Headless-Tests für Spec 047 (Aufnahme mit B, Upload mit Keep-alive und 32-KB-Chunks).

Nutzt die Lua-Umgebung aus test_tiles.py (lupa) und ergänzt Attrappen für playdate.network.http,
playdate.file, playdate.sound.micinput und eine stellbare Uhr. Ohne lupa übersprungen.
"""
import json

import pytest

from test_tiles import SRC, golden, last_draws, lua, receive  # noqa: F401  (lua ist eine Fixture)

EXTRA = r"""
NOW = 0
playdate.getCurrentTimeMilliseconds = function() return NOW end

-- HTTP-Attrappe: jede Verbindung merkt sich Anfragen; respond/closed lösen die Callbacks aus
HTTP = { conns = {} }
local function newConn(server, port, ssl)
  local c = { server = server, port = port, ssl = ssl, keepAlive = false, closed = 0, requests = {},
              status = nil, body = "", headers = nil }
  function c:setConnectTimeout() end
  function c:setKeepAlive(f) self.keepAlive = f end
  function c:setRequestCompleteCallback(f) self.complete = f end
  function c:setConnectionClosedCallback(f) self.onClosed = f end
  local function send(self, method, path, body)
    self.requests[#self.requests + 1] = { method = method, path = path, body = body }
    self.status, self.body = nil, ""
    return true
  end
  function c:get(path, h) return send(self, "GET", path) end
  function c:post(path, h, body) return send(self, "POST", path, body) end
  function c:query(method, path, h, body) return send(self, method, path, body) end
  function c:getResponseStatus() return self.status end
  function c:getBytesAvailable() return #self.body end
  function c:read(n) return self.body:sub(1, n) end
  function c:getResponseHeaders() return self.headers end
  function c:getError() return self.status == nil and "weg" or nil end
  function c:close() self.closed = self.closed + 1 end
  function c:respond(status, body) self.status, self.body = status, body or ""; self.complete() end
  function c:serverClose() self.onClosed() end
  return c
end
playdate.network = {
  setEnabled = function(_, cb) cb(nil) end,
  http = { new = function(server, port, ssl) local c = newConn(server, port, ssl); HTTP.conns[#HTTP.conns + 1] = c; return c end },
}

-- Dateien im Speicher
FILES = {}
playdate.file = {
  kFileRead = 1, kFileWrite = 2,
  exists = function(p) return FILES[p] ~= nil end,
  mkdir = function() end,
  delete = function(p) FILES[p] = nil end,
  getSize = function(p) return #(FILES[p] or "") end,
  open = function(p, mode)
    if mode == 1 and not FILES[p] then return nil end
    if mode == 2 then FILES[p] = "" end
    local f = { pos = 0 }
    function f:seek(n) self.pos = n end
    function f:read(n) local d = FILES[p]:sub(self.pos + 1, self.pos + n); self.pos = self.pos + #d; return d end
    function f:write(s) FILES[p] = FILES[p] .. s end
    function f:close() end
    return f
  end,
}

-- Mikrofon
MIC = { level = 0, listening = false, cb = nil }
playdate.sound = {
  kFormat8bitMono = 0, kWaveSine = 0,
  sample = { new = function(sec) return { save = function(self, path)
    FILES[path] = string.rep("H", 44) .. string.rep(string.char(130), 500) end } end },
  synth = { new = function() return { playNote = function() end } end },
  micinput = {
    recordToSample = function(buf, cb) MIC.cb = function() cb(buf) end; return true end,
    stopRecording = function() if MIC.cb then local f = MIC.cb; MIC.cb = nil; f() end end,
    startListening = function() MIC.listening = true; return true, "device" end,
    stopListening = function() MIC.listening = false end,
    getLevel = function() return MIC.level end,
  },
}
Config.server, Config.port, Config.ssl, Config.token = "example.invalid", 443, true, "pkd_test"
Config.maxRecordSeconds, Config.step, Config.signed = 30, 5, false
"""


@pytest.fixture()
def env(lua):  # noqa: F811
    lua.rt.execute(EXTRA)
    lua.rt.execute((SRC / "recorder.lua").read_text(encoding="utf-8"))
    return lua


def run(env, code):
    return env.rt.execute(code)


# ---------- Keep-alive (net.lua) ----------

def test_connection_reused_with_keepalive(env):
    g = env.globals()
    run(env, "GOT = {}")
    cb = env.rt.eval("function(ok, st, body) GOT[#GOT + 1] = {ok = ok, st = st, body = body} end")
    assert g.Net.request("GET", "/a", None, cb) is True
    c = g.HTTP.conns[1]
    assert c.keepAlive is True and g.Net.busy is True
    assert g.Net.request("GET", "/b", None, cb) is False          # eine Anfrage gleichzeitig
    c.respond(c, 200, '{"x":1}')
    assert g.Net.busy is False and g.GOT[1].ok is True and g.GOT[1].body == '{"x":1}'
    g.NOW = 5000
    g.Net.request("PUT", "/rec/r1/chunk/0", "abc", cb)
    c.respond(c, 200, "{}")
    assert g.Net.opened == 1 and len(g.HTTP.conns) == 1 and c.closed == 0
    assert [c.requests[i].method for i in (1, 2)] == ["GET", "PUT"]
    # anderer Server (neu gekoppelt): alte Verbindung zu, neue auf
    g.Config.server = "other.invalid"
    g.Net.request("GET", "/a", None, cb)
    assert g.Net.opened == 2 and c.closed == 1 and g.HTTP.conns[2].server == "other.invalid"


def test_connection_dropped_after_error_close_idle_and_watchdog(env):
    g = env.globals()
    run(env, "GOT = {}")
    cb = env.rt.eval("function(ok, st) GOT[#GOT + 1] = {ok = ok, st = st} end")
    g.Net.request("GET", "/a", None, cb)
    c1 = g.HTTP.conns[1]
    c1.serverClose(c1)                                  # Abbruch mitten in der Anfrage
    assert g.GOT[1].ok is False and g.GOT[1].st == 0 and g.Net.busy is False
    g.Net.request("GET", "/a", None, cb)
    assert g.Net.opened == 2
    c2 = g.HTTP.conns[2]
    c2.respond(c2, 0, "")                              # Status 0: Fehler, Verbindung weg
    assert g.GOT[2].ok is False and c2.closed == 1
    g.Net.request("GET", "/a", None, cb)
    c3 = g.HTTP.conns[3]
    c3.respond(c3, 503, "")                            # HTTP-Fehler: Verbindung bleibt brauchbar
    g.Net.request("GET", "/a", None, cb)
    assert g.Net.opened == 3
    c3.respond(c3, 200, "{}")
    c3.serverClose(c3)                                 # Server schließt im Leerlauf
    g.Net.request("GET", "/a", None, cb)
    assert g.Net.opened == 4
    c4 = g.HTTP.conns[4]
    c4.respond(c4, 200, "{}")
    g.NOW = 21000                                      # länger als 20 s unbenutzt
    g.Net.request("GET", "/a", None, cb)
    assert g.Net.opened == 5 and c4.closed == 1
    g.NOW = 90000                                      # kein Callback: Wächter
    g.Net.update()
    assert g.Net.busy is False and g.GOT[len(g.GOT)].ok is False
    assert g.Net.lastError == "Zeitüberschreitung"


# ---------- Chunks und Diagnose (outbox.lua) ----------

def capture(env):
    run(env, """
      CALLS = {}
      Net.request = function(method, path, body, cb) CALLS[#CALLS + 1] = {method = method, path = path, body = body, cb = cb}; return true end
    """)
    return env.globals()


def drive(env, have="[]"):
    """Outbox bis zum Ende fahren; liefert (Chunk-Längen, done-Meta)."""
    g = capture(env)
    sizes, meta = [], None
    for _ in range(20):
        n = len(g.CALLS)
        g.Outbox.update()
        if len(g.CALLS) == n:
            break
        call = g.CALLS[len(g.CALLS)]
        if call.method == "GET":
            call.cb(True, 200, json.dumps({"have": json.loads(have), "status": "uploading"}))
        elif call.method == "PUT":
            sizes.append(len(call.body))
            g.NOW = g.NOW + 1000
            call.cb(True, 200, "{}")
        else:
            meta = json.loads(call.body)
            call.cb(True, 200, "{}")
    return sizes, meta


def test_chunks_32k_and_diag(env):
    g = env.globals()
    g.FILES["rec/r1.raw"] = "x" * 70000
    g.Outbox.addRecording("r1", 70000, 8820)
    item = g.Outbox["items"][1]
    assert item.chunks == 3 and item.size == 32768
    sizes, meta = drive(env)
    assert sizes == [32768, 32768, 70000 - 65536]
    assert meta["chunks"] == 3 and meta["rate"] == 8820
    c = meta["client"]
    assert c["chunks"] == 3 and c["kb"] == 69 and c["chunk_kb"] == 32 and c["up_ms"] == 3000 and c["fails"] == 0
    assert all(isinstance(v, int) for v in c.values()) and len(c) <= 8
    assert len(g.Outbox["items"]) == 0 and g.FILES["rec/r1.raw"] is None


def test_legacy_item_uploads_with_8k(env):
    g = env.globals()
    g.FILES["rec/old.raw"] = "y" * 20000
    g.Outbox["items"] = env.table_from([env.table_from(
        {"kind": "rec", "id": "old", "chunks": 3, "rate": 8820, "bytes": 20000})])  # aus Version 0.5 (ohne size)
    sizes, meta = drive(env, have="[0]")
    assert sizes == [8192, 20000 - 16384]               # Chunk 0 hatte der Server schon
    assert meta["chunks"] == 3 and meta["client"]["chunk_kb"] == 8


# ---------- Inbox pausiert während des Uploads ----------

def test_inbox_polls_rarely_while_recording_waits(env):
    g = capture(env)

    def polls():
        return sum(1 for i in range(1, len(g.CALLS) + 1) if g.CALLS[i].path.startswith("/inbox"))

    g.Inbox.update()
    assert polls() == 1
    g.NOW = 6000
    g.Inbox.update()
    assert polls() == 2                                  # ohne Aufnahme alle 5 s
    g.Outbox.addRecording("r2", 1000, 8820)
    for t in (12000, 20000, 35000):
        g.NOW = t
        g.Inbox.update()
    assert polls() == 2                                  # Upload wartet: höchstens alle 30 s
    g.NOW = 36001
    g.Inbox.update()
    assert polls() == 3
    g.Inbox.nextPoll = 0                                 # erzwungener Abruf geht immer
    g.NOW = 37000
    g.Inbox.update()
    assert polls() == 4


# ---------- Downsampling ----------

def downsample(env, data, step, signed):
    """Bytes als Lua-String (ohne Umweg über Python-Strings) durch Recorder.downsample schicken."""
    f = env.rt.eval("""function(t, step, signed)
      local o = {}
      for i = 1, #t do o[i] = string.char(t[i]) end
      local out = {}
      local n = Recorder.downsample(table.concat(o), 1, step, signed,
        function(b) for _, v in ipairs(b) do out[#out + 1] = v end end, nil)
      return n, out
    end""")
    n, out = f(env.table_from(list(data)), step, signed)
    out = env.from_lua(out) or []
    assert n == len(out)
    return out


def test_downsample_averages_unsigned(env):
    assert downsample(env, [128, 130, 132, 134, 136, 0, 0, 0, 0, 1, 255, 255], 5, False) == [132, 0]
    assert downsample(env, [10, 11, 13, 200, 200, 201], 3, False) == [11, 200]  # 34/3 = 11,3; 601/3 = 200,3
    # Rauschen um die Mitte wird glatt: abwechselnd 128 ± 50 → 128 bzw. 138 (Rest der ungeraden Zahl)
    assert downsample(env, [178, 78, 178, 78, 128], 5, False) == [128]


def test_downsample_averages_signed(env):
    # -1, -1, 1, 1, -2 → -0,4 → 0;  -128 ×5 → 0x80;  100, 100, 101, 101, 101 → 100,6 → 101
    assert downsample(env, [0xFF, 0xFF, 1, 1, 0xFE, 0x80, 0x80, 0x80, 0x80, 0x80, 100, 100, 101, 101, 101], 5, True) \
        == [0, 0x80, 101]
    assert downsample(env, [0xF6, 0xF6, 0xF5], 3, True) == [0xF6]   # -10, -10, -11 → -10,3 → -10


# ---------- Bedienung (main.lua) ----------

@pytest.fixture()
def app(env):
    g = env.globals()
    run(env, """
      import = function() end
      playdate.timer = { updateTimers = function() end, performAfterDelay = function() end }
      playdate.getSystemMenu = function() return { addMenuItem = function() end } end
      playdate.getCrankChange = function() return 0 end
      playdate.keyboard = { isVisible = function() return false end, left = function() return 200 end }
      playdate.datastore.write({ host = "example.invalid", port = 443, ssl = true, token = "pkd_test" }, "settings")
    """)
    for name in ("settings", "pairing", "renderer", "main"):
        env.rt.execute((SRC / f"{name}.lua").read_text(encoding="utf-8"))
    assert g.Pairing.active is False
    return env


def test_short_b_closes_window_and_a_does_not_record(app):
    g = app.globals()
    receive(app, [{"id": 1, "key": "heute-x", "ansicht": "basis", "r": golden("heute")},
                  {"id": 2, "key": "frage-1", "ansicht": "fenster", "r": golden("frage")}])
    assert g.playdate.AButtonDown is None                 # A halten nimmt nicht mehr auf
    g.NOW = 1000
    g.playdate.BButtonDown()
    g.NOW = 1200
    g.playdate.update()
    g.playdate.BButtonUp()
    assert g.Recorder.recording is False
    assert g.View.windows()[1] is None


def test_b_hold_records_latched_overlay_and_b_ends(app):
    g = app.globals()
    receive(app, [{"id": 1, "key": "heute-x", "ansicht": "basis", "r": golden("heute")}])
    g.NOW = 1000
    g.playdate.BButtonDown()
    g.NOW = 1300
    g.playdate.update()
    assert g.Recorder.recording is False                  # noch nicht lang genug
    g.NOW = 1450
    g.playdate.update()
    assert g.Recorder.recording is True and g.MIC.listening is True
    g.playdate.BButtonUp()
    assert g.Recorder.recording is True                   # eingerastet
    g.MIC.level = 0.5
    g.NOW = 4500
    g.playdate.update()
    last = g.FAKE.last[len(g.FAKE.last)]
    assert last.w == 30
    data = app.from_lua(last.data)
    idx = {k: g.Tiles.index(g.Tiles.glyph(k)) for k in ("bar-left", "bar-right", "bar-8", "bar-0", "frame-tl")}
    assert data.count(idx["bar-8"]) == 12 and data.count(idx["bar-0"]) == 12   # halber Balken über 24 Zellen
    assert idx["bar-left"] in data and idx["bar-right"] in data and data[0] == idx["frame-tl"]
    title = [g.Tiles.index(i | 0x1000) for i in app.from_lua(g.Tiles.text("Aufnahme", True))]
    assert data[30 + 2:30 + 2 + len(title)] == title
    secs = [g.Tiles.index(i | 0x1000) for i in app.from_lua(g.Tiles.text("3 / 30 s"))]
    assert data[60 - 2 - len(secs):58] == secs
    # B beendet: Aufnahme in den Puffer, Fenster weg
    g.playdate.BButtonDown()
    assert g.Recorder.recording is False and g.MIC.listening is False
    g.playdate.BButtonUp()
    for _ in range(3):
        g.playdate.update()
    assert g.Outbox.hasRecording() is True
    assert g.Outbox["items"][1].bytes == 100              # 500 Bytes / 5
    n = len(g.FAKE.last)
    g.View.dirty = True
    g.playdate.update()
    assert all(g.FAKE.last[i].w != 30 for i in range(n + 1, len(g.FAKE.last) + 1))


def test_max_length_closes_overlay(app):
    g = app.globals()
    g.NOW = 0
    g.playdate.BButtonDown()
    g.NOW = 500
    g.playdate.update()
    assert g.Recorder.recording is True
    g.NOW = 33000                                         # Höchstdauer plus Puffer überschritten
    g.playdate.update()
    assert g.Recorder.recording is False
    g.playdate.BButtonUp()                                # Loslassen nach dem Ende: kein Fenster schließen, nichts
    assert g.Recorder.recording is False
