"""Headless-Tests für Spec 047 (Aufnahme mit B, Upload mit Keep-alive) und Spec 048 (Netz).

Nutzt die Lua-Umgebung aus test_tiles.py (lupa) und ergänzt Attrappen für playdate.network.http und .tcp,
playdate.file, playdate.sound.micinput und eine stellbare Uhr. Ohne lupa übersprungen.
"""
import json
import re

import pytest

from test_tiles import SRC, golden, last_draws, lua, receive  # noqa: F401  (lua ist eine Fixture)

EXTRA = r"""
NOW = 0
playdate.getCurrentTimeMilliseconds = function() return NOW end

-- HTTP-Attrappe: jede Verbindung merkt sich Anfragen; respond/closed lösen die Callbacks aus
HTTP = { conns = {} }
local function newConn(server, port, ssl)
  local c = { server = server, port = port, ssl = ssl, keepAlive = false, closed = 0, requests = {},
              status = nil, body = "", headers = nil, readTimeout = nil }
  function c:setConnectTimeout() end
  function c:setReadTimeout(s) self.readTimeout = s end
  function c:setRequestCallback(f) self.onData = f end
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
  function c:read(n) local d = self.body:sub(1, n); self.body = self.body:sub(n + 1); return d end
  function c:getResponseHeaders() return self.headers end
  function c:getError() return self.status == nil and "weg" or nil end
  function c:close() self.closed = self.closed + 1 end
  function c:respond(status, body) self.status, self.body = status, body or ""; self.complete() end
  function c:serverClose() self.onClosed() end
  return c
end
-- TCP-Attrappe: open/write/getSentBytesPending/read; SENT_STEP Bytes gehen je Frame „über die Luft“
TCP = { conns = {}, openOk = true, openErr = nil }
SENT_STEP = 4096
local function newTcp(server, port, ssl)
  local c = { server = server, port = port, ssl = ssl, out = {}, written = 0, pending = 0, inbuf = "", closed = 0 }
  function c:setConnectTimeout() end
  function c:setConnectionClosedCallback(f) self.onClosed = f end
  function c:open(cb) self.openCb = cb; return true end
  function c:write(d) self.out[#self.out + 1] = d; self.written = self.written + #d; self.pending = self.pending + #d; return true end
  function c:getSentBytesPending() return self.pending end
  function c:getBytesAvailable() return #self.inbuf end
  function c:read(n) local d = self.inbuf:sub(1, n); self.inbuf = self.inbuf:sub(n + 1); return d, #d end
  function c:close() self.closed = self.closed + 1 end
  function c:data() return table.concat(self.out) end
  function c:tick() self.pending = math.max(0, self.pending - SENT_STEP) end
  function c:reply(s) self.inbuf = self.inbuf .. s end
  return c
end
SETENABLED = 0
playdate.network = {
  setEnabled = function(_, cb) SETENABLED = SETENABLED + 1; if cb then cb(nil) end end,
  http = { new = function(server, port, ssl) local c = newConn(server, port, ssl); HTTP.conns[#HTTP.conns + 1] = c; return c end },
  tcp = { new = function(server, port, ssl)
    if TCP.newFails then return nil, "nein" end
    local c = newTcp(server, port, ssl); TCP.conns[#TCP.conns + 1] = c; return c end },
}

-- Dateien im Speicher
FILES = {}
playdate.file = {
  kFileRead = 1, kFileWrite = 2,
  exists = function(p) return FILES[p] ~= nil end,
  mkdir = function() end,
  delete = function(p) FILES[p] = nil end,
  listFiles = function(dir)
    local out = {}
    for p in pairs(FILES) do
      local name = p:match("^" .. dir .. "/(.+)$")
      if name then out[#out + 1] = name end
    end
    table.sort(out)
    return out
  end,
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
    for name in ("opus", "recorder", "netztest"):   # Spec 049: ohne opusrec (C-Teil) PCM-Rückfall „kein_c“
        lua.rt.execute((SRC / f"{name}.lua").read_text(encoding="utf-8"))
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


# ---------- Senden am Stück, alte Einträge, Diagnose (outbox.lua) ----------

def capture(env):
    run(env, """
      CALLS = {}
      Net.request = function(method, path, body, cb) CALLS[#CALLS + 1] = {method = method, path = path, body = body, cb = cb}; return true end
    """)
    return env.globals()


def drive(env, have="[]", put_status=(), done_status=()):
    """Outbox bis zum Ende fahren; liefert (Chunk-Längen, done-Meta). put_status/done_status: Antworten
    der ersten PUTs bzw. dones (danach 200); die Pause nach Fehlern wird übersprungen."""
    g = capture(env)
    puts, dones = list(put_status), list(done_status)
    sizes, meta = [], None
    for _ in range(40):
        n = len(g.CALLS)
        g.Outbox.retryAt = 0
        g.Outbox.update()
        if len(g.CALLS) == n:
            break
        call = g.CALLS[len(g.CALLS)]
        if call.path == "/rec/diag":
            call.cb(True, 200, "{}")
        elif call.method == "GET":
            call.cb(True, 200, json.dumps({"have": json.loads(have), "status": "uploading"}))
        elif call.method == "PUT":
            st = puts.pop(0) if puts else 200
            if st == 200:
                sizes.append(len(call.body))
            g.NOW = g.NOW + 1000
            call.cb(st == 200, st, "{}")
        else:
            meta = json.loads(call.body)
            st = dones.pop(0) if dones else 200
            call.cb(st == 200, st, "{}")
    return sizes, meta


def test_recording_goes_in_one_request_with_diag(env):
    g = env.globals()
    g.FILES["rec/r1.raw"] = "x" * 265000
    g.Outbox.addRecording("r1", 265000, 8820)
    item = g.Outbox["items"][1]
    assert item.chunks == 1 and item.size == 265000
    sizes, meta = drive(env)
    assert sizes == [265000]                              # ein PUT /chunk/0 mit allem
    assert [g.CALLS[i].method for i in range(1, len(g.CALLS) + 1)] == ["GET", "PUT", "POST"]
    assert g.CALLS[2].path == "/rec/r1/chunk/0" and meta["chunks"] == 1 and meta["rate"] == 8820
    c = meta["client"]
    # Spec 049: kb und fails fallen weg (Größe kennt der Server, Fehlschläge gehen als upload_fail), dafür codec
    assert c["up_ms"] == 1000 and "kb" not in c and "fails" not in c and "chunks" not in c and len(c) <= 8
    # Spec 048: Anfragen, KB/s × 10 (265000 B in 1000 ms = 258,7 KB/s), Aufbau (GET ohne Zeit), Weg
    assert c["req"] == 1 and c["kbps"] == 2587 and c["conn_ms"] == 0 and c["weg"] == "http"
    assert len(c) <= 8 and all(re.fullmatch(r"[a-z_][a-z0-9_]{0,15}", k) for k in c)
    assert all(isinstance(v, int) and not isinstance(v, bool) for k, v in c.items() if k != "weg")
    assert len(g.Outbox["items"]) == 0 and g.FILES["rec/r1.raw"] is None
    assert g.Outbox.status("r1").state == "done"


@pytest.mark.parametrize("size,parts", [(None, [20000]), (32768, [20000])])
def test_legacy_items_upload_unchanged(env, size, parts):
    """Einträge aus 0.5 (ohne size = 8 KB) und aus dem ersten Stand von 0.6 (32 KB): Spec 048 schickt den
    ganzen Rest in einem Chunk."""
    g = env.globals()
    g.FILES["rec/old.raw"] = "y" * 20000
    entry = {"kind": "rec", "id": "old", "chunks": 3 if size is None else 1, "rate": 8820, "bytes": 20000}
    if size:
        entry["size"] = size
    g.Outbox["items"] = env.table_from([env.table_from(entry)])
    sizes, meta = drive(env)
    assert sizes == parts and meta["chunks"] == len(parts)
    assert g.FILES["rec/old.raw"] is None


def test_413_from_old_server_splits_into_32k(env):
    g = env.globals()
    g.FILES["rec/big.raw"] = "z" * 70000
    g.Outbox.addRecording("big", 70000, 8820)
    sizes, meta = drive(env, put_status=[413])
    assert sizes == [32768, 32768, 70000 - 65536] and meta["chunks"] == 3


def test_file_kept_until_done_confirmed_retry_with_backoff_and_restart(env):
    """Spec 047: RAW und Eintrag erst nach done mit 2xx weg; Fehlschläge mit wachsender Pause neu;
    der Eintrag steht im datastore und lädt nach einem Neustart weiter."""
    g = capture(env)
    g.FILES["rec/k1.raw"] = "k" * 5000
    g.Outbox.addRecording("k1", 5000, 8820)
    g.Outbox.update()
    g.CALLS[1].cb(True, 200, json.dumps({"have": [], "status": "uploading"}))
    g.Outbox.update()
    g.CALLS[2].cb(False, 0, None)                          # PUT scheitert: Netz weg
    assert g.Outbox.retryAt == 2000 and g.Outbox.backoff == 4
    assert g.FILES["rec/k1.raw"] is not None and len(g.Outbox["items"]) == 1
    g.Outbox.update()
    assert len(g.CALLS) == 2                               # Pause läuft noch
    g.NOW = 2000
    g.Outbox.update()
    assert g.SETENABLED == 1                               # Spec 048: WLAN vor dem neuen Versuch an
    g.CALLS[3].cb(True, 200, "{}")                         # PUT geht durch
    g.Outbox.update()
    diag = g.CALLS[4]                                      # Spec 048: Fehler-Diagnose, sobald Netz da ist
    assert diag.path == "/rec/diag"
    d = json.loads(diag.body)
    assert d["why"] == "upload_fail" and d["status"] == 0 and d["kb"] == 5 and d["try"] == 1 and len(d) <= 8
    diag.cb(True, 200, "{}")
    g.Outbox.update()
    assert g.CALLS[5].path == "/rec/k1/done"
    g.CALLS[5].cb(False, 503, "")                          # done scheitert (Server)
    assert g.Outbox.retryAt == 2000 + 2000 and g.Outbox.backoff == 4   # PUT ging durch: Pause wieder kurz
    assert g.FILES["rec/k1.raw"] is not None and g.Outbox.status("k1").state == "later"
    g.NOW = 6000
    g.Outbox.update()
    g.CALLS[6].cb(False, 400, "")                          # auch ein 4xx auf done löscht nichts
    assert g.FILES["rec/k1.raw"] is not None and len(g.Outbox["items"]) == 1
    # Neustart: Eintrag aus dem datastore, Stand beim Server neu abfragen
    g.Outbox["items"] = env.table_from([])
    g.Outbox.load()
    item = g.Outbox["items"][1]
    assert item.id == "k1" and item.next is None and item.size == 5000
    g.Outbox.retryAt = 0
    g.Outbox.backoff = 2
    g.Outbox.update()
    assert g.CALLS[7].method == "GET"
    g.CALLS[7].cb(True, 200, json.dumps({"have": [0], "status": "uploading"}))
    g.Outbox.update()
    assert g.CALLS[8].path == "/rec/k1/done"
    g.CALLS[8].cb(True, 200, "{}")
    assert g.FILES["rec/k1.raw"] is None and len(g.Outbox["items"]) == 0


def test_missing_file_does_not_block_buffer(env):
    g = capture(env)
    g.Outbox.addRecording("weg", 100, 8820)
    g.Outbox.addRecording("weg2", 100, 8820)
    g.FILES["rec/weg2.raw"] = "w" * 100
    g.Outbox.addChoice(5, "ja")
    g.Outbox.update()
    assert g.CALLS[1].path == "/interaction"              # Spec 048: Interaktionen vor Aufnahmen
    g.CALLS[1].cb(True, 200, "{}")
    g.Outbox.update()                                      # neueste Aufnahme zuerst: weg2
    assert g.CALLS[2].path == "/rec/weg2"
    g.FILES["rec/weg2.raw"] = None
    g.CALLS[2].cb(False, 0, None)
    g.Outbox.retryAt = 0
    g.Outbox.update()                                      # weg2 fehlt jetzt: raus, Puffer läuft weiter
    assert len(g.Outbox["items"]) == 1 and g.Outbox.info == "Aufnahme fehlt"
    g.Outbox.update()
    assert len(g.Outbox["items"]) == 0


def test_recover_after_crash(env):
    """Nach einem Absturz: WAV ohne Eintrag wird neu verarbeitet, RAW ohne Eintrag kommt in den Puffer,
    ein WAV neben einem schon gepufferten RAW fällt weg."""
    g = env.globals()
    run(env, 'FILES["rec/a1.wav"] = string.rep("H", 44) .. string.rep(string.char(130), 50)')
    g.FILES["rec/a1.raw"] = "halb"
    g.FILES["rec/b2.raw"] = "r" * 300
    g.FILES["rec/c3.raw"] = "c" * 10
    g.FILES["rec/c3.wav"] = "H" * 44
    g.Outbox.addRecording("c3", 10, 8820)
    assert g.Recorder.recover() == 2
    while g.Recorder.processing:
        g.Recorder.update()
    ids = sorted(g.Outbox["items"][i].id for i in range(1, len(g.Outbox["items"]) + 1))
    assert ids == ["a1", "b2", "c3"]
    # Spec 049: leise Aufnahme normalisiert (Spitze 2 → Verstärkung höchstens x8: 128 + 2·8 = 144)
    assert env.rt.eval('FILES["rec/a1.raw"] == string.rep(string.char(144), 10)') is True
    assert g.FILES["rec/a1.wav"] is None and g.FILES["rec/c3.wav"] is None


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
    g.NOW = 7000
    g.Inbox.update()
    assert polls() == 2                                  # Spec 048: Aufnahme will senden → Inbox wartet
    g.Outbox.retryAt = 10 ** 6                           # Pause nach einem Fehler: Inbox darf wieder
    for t in (12000, 20000, 30000):
        g.NOW = t
        g.Inbox.update()
    assert polls() == 2                                  # Upload wartet: höchstens alle 25 s (Spec 048)
    g.NOW = 31001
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
      MENU = {}
      playdate.getSystemMenu = function() return {
        addMenuItem = function(_, title, cb) MENU[#MENU + 1] = { title = title, cb = cb } end,
        addCheckmarkMenuItem = function(_, title, v, cb) MENU[#MENU + 1] = { title = title, cb = cb } end,
      } end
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
    # B beendet: Aufnahme in den Puffer, Fenster bleibt und zeigt das Senden
    g.playdate.BButtonDown()
    assert g.Recorder.recording is False and g.MIC.listening is False
    g.playdate.BButtonUp()
    for _ in range(3):
        g.playdate.update()
    assert g.Outbox.hasRecording() is True
    assert g.Outbox["items"][1].bytes == 100              # 500 Bytes / 5
    assert window(app) is not None


def window(app):
    """Tiles des Fensters „Aufnahme“/„Senden“ nach einem neuen Zeichnen, None wenn es zu ist."""
    g = app.globals()
    n = len(g.FAKE.last)
    g.View.dirty = True
    g.playdate.update()
    wins = [g.FAKE.last[i] for i in range(n + 1, len(g.FAKE.last) + 1) if g.FAKE.last[i].w == 30]
    return app.from_lua(wins[-1].data) if wins else None


def glyph_count(app, data, name):
    g = app.globals()
    return data.count(g.Tiles.index(g.Tiles.glyph(name)))


def text_in(app, data, row, s, inv=False):
    g = app.globals()
    ids = [g.Tiles.index(i | (0x1000 if inv else 0)) for i in app.from_lua(g.Tiles.text(s))]
    line = data[row * 30:(row + 1) * 30]
    return any(line[k:k + len(ids)] == ids for k in range(31 - len(ids)))


def record(app, start=0):
    """Aufnahme mit B halten und B beenden; danach Net durch eine Attrappe ersetzt (CALLS, PROG_*)."""
    g = app.globals()
    run(app, """
      CALLS = {}
      PROG_READ, PROG_TOTAL = nil, nil
      Net.request = function(method, path, body, cb)
        if Net.busy then return false end
        CALLS[#CALLS + 1] = {method = method, path = path, len = body and #body or 0, cb = cb}; Net.busy = true; return true
      end
      Net.progress = function() return PROG_READ, PROG_TOTAL, nil end
    """)
    g.Net.busy = False
    g.NOW = start
    g.playdate.BButtonDown()
    g.NOW = start + 500
    g.playdate.update()
    assert g.Recorder.recording is True
    g.playdate.BButtonUp()
    g.playdate.BButtonDown()                              # beendet
    g.playdate.BButtonUp()
    while g.Recorder.processing:
        g.playdate.update()
    return g


def answer(app, *args):
    g = app.globals()
    g.Net.busy = False
    g.CALLS[len(g.CALLS)].cb(*args)


def until(app, method):
    """update(), Inbox-Abrufe beantworten, bis die Outbox eine Anfrage mit method stellt."""
    g = app.globals()
    for _ in range(5):
        g.playdate.update()
        last = g.CALLS[len(g.CALLS)] if len(g.CALLS) else None
        probe = last and last.path == "/rec/probe?n=0"          # Spec 048: Vorwärmen
        if last and last.method == method and not last.path.startswith("/inbox") and not probe and g.Net.busy:
            return last
        if last and (last.path.startswith("/inbox") or last.path == "/rec/probe?n=0") and g.Net.busy:
            answer(app, True, 200, json.dumps({"cards": [], "next": 0}),
                   app.table_from({"x-pdc-format": "tiles-1"}))
    raise AssertionError(method)


def test_send_window_phases_without_upload_progress(app):
    g = record(app)
    until(app, "GET")
    data = window(app)
    assert text_in(app, data, 3, "verbinde …") and text_in(app, data, 1, "1 KB", inv=True)
    answer(app, True, 200, json.dumps({"have": [], "status": "uploading"}))
    put = until(app, "PUT")
    assert put.path.endswith("/chunk/0") and put.len == 100
    g.NOW = g.NOW + 4000
    data = window(app)
    assert text_in(app, data, 3, "sende 1 KB … 4 s")
    full, empty = glyph_count(app, data, "bar-8"), glyph_count(app, data, "bar-0")
    assert full <= 4 and full + empty == 24               # laufender Block, kein Fortschritt
    answer(app, True, 200, "{}")
    until(app, "POST")
    data = window(app)
    assert text_in(app, data, 3, "warte auf Bestätigung …")
    answer(app, True, 200, "{}")
    data = window(app)
    # ohne C-Teil (Attrappe ohne opusrec) lief der PCM-Rückfall: nie still (Spec 049)
    assert text_in(app, data, 3, "ohne Opus gesendet") and glyph_count(app, data, "bar-8") == 24
    g.NOW = g.NOW + 2500
    assert window(app) is None                            # schließt nach kurzer Zeit von selbst


def test_send_window_uses_real_progress_if_sdk_reports_it(app):
    g = record(app)
    until(app, "GET")
    answer(app, True, 200, json.dumps({"have": [], "status": "uploading"}))
    until(app, "PUT")
    g.PROG_READ, g.PROG_TOTAL = 50, 100                   # getProgress meldet den Körper: echter Balken
    data = window(app)
    assert glyph_count(app, data, "bar-8") == 12 and text_in(app, data, 3, "sende 1/1 KB")
    g.PROG_READ, g.PROG_TOTAL = 0, 7                      # nur die Antwort: laufender Block, kein Prozentwert
    data = window(app)
    assert glyph_count(app, data, "bar-8") <= 4


def test_send_window_failure_and_b_closes_while_upload_continues(app):
    g = record(app)
    until(app, "GET")
    answer(app, False, 0, None)                           # GET /rec scheitert
    data = window(app)
    assert text_in(app, data, 3, "wird später gesendet")
    g.NOW = g.NOW + 3500
    assert window(app) is None
    assert g.Outbox.hasRecording() is True                # bleibt im Puffer
    # zweite Aufnahme; Fenster mit B schließen, der Upload läuft weiter
    g = record(app, start=g.NOW + 1000)
    assert window(app) is not None
    g.playdate.BButtonDown()
    g.playdate.BButtonUp()
    assert g.Recorder.recording is False and window(app) is None
    g.Outbox.retryAt = 0
    until(app, "GET")


def test_max_length_ends_recording_window_shows_sending(app):
    g = app.globals()
    g.NOW = 0
    g.playdate.BButtonDown()
    g.NOW = 500
    g.playdate.update()
    assert g.Recorder.recording is True
    g.NOW = 33000                                         # Höchstdauer plus Puffer überschritten
    g.playdate.update()
    assert g.Recorder.recording is False
    g.playdate.BButtonUp()                                # Loslassen nach dem Ende: nichts
    assert g.Recorder.recording is False
    data = window(app)
    title = [g.Tiles.index(i | 0x1000) for i in app.from_lua(g.Tiles.text("Senden", True))]
    assert data[32:32 + len(title)] == title
