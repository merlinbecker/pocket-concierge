"""Headless-Tests für Spec 048 (Netz des Playdate): Lesezeit, Pause, Rest alter Einträge als ein Chunk,
neueste Aufnahme zuerst, Diagnose, Upload über die TCP-API mit Fortschritt und Rückfall, Netztest.

Nutzt die Attrappen aus test_aufnahme.py (HTTP, TCP, Dateien, Uhr). Ohne lupa übersprungen.
"""
import json
import re

import pytest

from test_aufnahme import answer, app, capture, env, record, run, until, window  # noqa: F401  (Fixtures)
from test_tiles import lua  # noqa: F401  (Fixture)

KEY = re.compile(r"[a-z_][a-z0-9_]{0,15}")


def calls(g):
    return [g.CALLS[i] for i in range(1, len(g.CALLS) + 1)]


# ---------- net.lua ----------

def test_read_timeout_30s_and_response_collected_while_arriving(env):
    g = env.globals()
    run(env, "GOT = {}")
    cb = env.rt.eval("function(ok, st, body) GOT[#GOT + 1] = {ok = ok, st = st, body = body} end")
    g.Net.request("GET", "/rec/probe?n=70000", None, cb)
    c = g.HTTP.conns[1]
    assert c.readTimeout == 30 and g.Net.READ_TIMEOUT_S == 30      # SDK-Vorgabe wäre 1 s
    c.body = "a" * 40000
    c.onData()                                                      # Daten kommen in Teilen an
    assert c.body == ""
    c.respond(c, 200, "b" * 30000)
    assert g.GOT[1].ok is True and len(g.GOT[1].body) == 70000 and g.GOT[1].body.startswith("aaa")


def test_status_0_without_error_is_failure(env):
    g = env.globals()
    run(env, "GOT = {}")
    cb = env.rt.eval("function(ok, st) GOT[#GOT + 1] = {ok = ok, st = st} end")
    g.Net.request("PUT", "/rec/x/chunk/0", "abc", cb)
    c = g.HTTP.conns[1]
    c.respond(c, 0, "")
    assert g.GOT[1].ok is False and g.GOT[1].st == 0 and c.closed == 1


# ---------- outbox.lua ----------

def test_backoff_capped_at_20s_and_wifi_woken(env):
    g = capture(env)
    g.FILES["rec/b1.raw"] = "b" * 1000
    g.Outbox.addRecording("b1", 1000, 8820)
    seen = []
    for k in range(8):
        g.NOW = 100000 * (k + 1)
        g.Outbox.update()
        g.CALLS[len(g.CALLS)].cb(False, 0, None)
        seen.append((g.Outbox.retryAt - g.NOW) // 1000)
    assert seen == [2, 4, 8, 16, 20, 20, 20, 20] and g.Outbox.BACKOFF_MAX == 20
    assert g.SETENABLED == 7                                        # vor jedem neuen Versuch (nicht vor dem ersten)


def drive(env, have, steps=40):
    g = capture(env)
    puts, meta = [], None
    for _ in range(steps):
        n = len(g.CALLS)
        g.Outbox.retryAt = 0
        g.Outbox.update()
        if len(g.CALLS) == n:
            break
        call = g.CALLS[len(g.CALLS)]
        if call.method == "GET":
            call.cb(True, 200, json.dumps({"have": have, "status": "uploading"}))
        elif call.method == "PUT":
            puts.append((call.path, call.body))
            call.cb(True, 200, "{}")
        elif call.path.endswith("/done"):
            meta = json.loads(call.body)
            call.cb(True, 200, "{}")
        else:
            call.cb(True, 200, "{}")
    return puts, meta


def legacy(env, rid, data, chunks):
    g = env.globals()
    run(env, f'FILES["rec/{rid}.raw"] = nil')
    g.FILES[f"rec/{rid}.raw"] = data
    g.Outbox["items"] = env.table_from([env.table_from({"kind": "rec", "id": rid, "chunks": chunks, "rate": 8820})])


def test_legacy_remainder_goes_as_one_chunk_with_next_index(env):
    """0.5 hat 15 von 33 Chunks zu 8 KB geschafft: der Rest geht als Chunk 15, done meldet chunks = 16."""
    g = env.globals()
    data = "".join(chr(65 + (i // 8192) % 26) for i in range(265000))
    legacy(env, "alt", data, 33)
    puts, meta = drive(env, list(range(15)))
    assert [p for p, _ in puts] == ["/rec/alt/chunk/15"]
    assert puts[0][1] == data[15 * 8192:]
    assert meta["chunks"] == 16
    assert g.FILES["rec/alt.raw"] is None and len(g.Outbox["items"]) == 0


def test_legacy_remainder_over_512k_is_split(env):
    data = "x" * 600000
    legacy(env, "gross", data, 74)
    puts, meta = drive(env, [0])
    assert [p for p, _ in puts] == ["/rec/gross/chunk/1", "/rec/gross/chunk/2"]
    assert [len(b) for _, b in puts] == [524288, 600000 - 8192 - 524288]
    assert "".join([data[:8192]] + [b for _, b in puts]) == data and meta["chunks"] == 3


def test_legacy_not_merged_if_server_has_chunks_behind_gap(env):
    data = "y" * 40000
    legacy(env, "luecke", data, 5)
    puts, _ = drive(env, [0, 1, 3])
    assert [len(b) for _, b in puts][:1] == [8192] and puts[0][0] == "/rec/luecke/chunk/2"


def test_newest_recording_first_interactions_before(env):
    g = capture(env)
    for rid in ("alt", "mitte", "neu"):
        g.FILES[f"rec/{rid}.raw"] = rid * 100
        g.Outbox.addRecording(rid, len(rid) * 100, 8820)
    g.Outbox["items"][1].next = 0                                   # angefangen, z. B. vor einem Fehler
    g.Outbox.addChoice(7, "ja")
    order = []
    for _ in range(20):
        n = len(g.CALLS)
        g.Outbox.retryAt = 0
        g.Outbox.update()
        if len(g.CALLS) == n:
            break
        c = g.CALLS[len(g.CALLS)]
        order.append(c.method + " " + c.path)
        if c.method == "GET":
            c.cb(True, 200, json.dumps({"have": [], "status": "uploading"}))
        else:
            c.cb(True, 200, "{}")
    assert order == ["POST /interaction",
                     "GET /rec/neu", "PUT /rec/neu/chunk/0", "POST /rec/neu/done",
                     "GET /rec/mitte", "PUT /rec/mitte/chunk/0", "POST /rec/mitte/done",
                     "PUT /rec/alt/chunk/0", "POST /rec/alt/done"]       # angefangene setzt fort


def test_upload_fail_diag_at_most_once_per_minute(env):
    g = capture(env)
    g.FILES["rec/f1.raw"] = "f" * 3000
    g.Outbox.addRecording("f1", 3000, 8820)
    g.Outbox.update()
    g.CALLS[1].cb(True, 200, json.dumps({"have": [], "status": "uploading"}))
    g.Net.lastError = "Zeit<über>schreitung lang"
    for t in (1000, 10000, 30000):
        g.NOW = t
        g.Outbox.retryAt = 0
        g.Outbox.update()
        g.CALLS[len(g.CALLS)].cb(False, 0, None)
    g.Outbox.backoff = 2                                            # Netz wieder da
    g.Outbox.retryAt = 0
    g.Outbox.update()
    diags = [c for c in calls(g) if c.path == "/rec/diag"]
    assert len(diags) == 1
    d = json.loads(diags[0].body)
    assert set(d) == {"why", "status", "err", "ms", "kb", "try", "weg"} and d["why"] == "upload_fail"
    assert d["err"] == "Zeitberschreitun" and all(KEY.fullmatch(k) for k in d)
    diags[0].cb(True, 200, "{}")
    g.NOW = 95000                                                   # nach einer Minute wieder erlaubt
    g.Outbox.retryAt = 0
    g.Outbox.update()
    g.CALLS[len(g.CALLS)].cb(False, 0, None)
    g.Outbox.backoff, g.Outbox.retryAt = 2, 0
    g.Outbox.update()
    assert len([c for c in calls(g) if c.path == "/rec/diag"]) == 2


# ---------- TCP-API (nettcp.lua) ----------

def tcp_send(env, rid, data):
    """Aufnahme bis zum TCP-PUT fahren; liefert die TCP-Verbindung (open noch offen)."""
    g = capture(env)
    g.Config.uploadTcp = True
    g.FILES[f"rec/{rid}.raw"] = data
    g.Outbox.addRecording(rid, len(data), 8820)
    g.Outbox.update()
    g.CALLS[1].cb(True, 200, json.dumps({"have": [], "status": "uploading"}))
    g.Outbox.update()
    return g


def test_tcp_request_is_wellformed_http_and_progress_grows(env):
    data = "".join(chr(97 + i % 26) for i in range(20000))
    g = tcp_send(env, "t1", data)
    c = g.TCP.conns[1]
    assert c.server == "example.invalid" and c.port == 443 and c.ssl is True and g.Net.busy is True
    assert g.NetTcp.progress() is None                              # noch nicht offen
    g.NOW = 400
    c.openCb(True)
    progress = []
    for _ in range(20):
        g.NetTcp.update()
        p = g.NetTcp.progress()
        progress.append(p)
        c.tick(c)
        if p == 1 and g.NetTcp.progress() == 1:
            break
    assert progress[0] < progress[1] < progress[2] and progress == sorted(progress)
    raw = c.data(c)
    head, body = raw.split("\r\n\r\n", 1)
    lines = head.split("\r\n")
    assert lines[0] == "PUT /rec/t1/chunk/0 HTTP/1.1"
    assert set(lines[1:]) == {"Host: example.invalid", "X-Token: pkd_test", "User-Agent: PocketConcierge-Playdate",
                              "Content-Type: application/octet-stream", f"Content-Length: {len(data)}",
                              "Connection: close"}
    assert body == data
    c.reply(c, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 18\r\n\r\n")
    g.NetTcp.update()
    assert g.Net.busy is True                                       # Körper fehlt noch
    c.reply(c, '{"ok": true, "n":0}'[:18])
    g.NetTcp.update()
    assert g.Net.busy is False and c.closed == 1
    assert g.Outbox["items"][1].next == 1
    g.Outbox.update()
    meta = json.loads(g.CALLS[len(g.CALLS)].body)
    assert meta["client"]["weg"] == "tcp" and meta["client"]["conn_ms"] == 400


def test_tcp_response_until_close_and_timeout(env):
    g = tcp_send(env, "t2", "z" * 100)
    c = g.TCP.conns[1]
    c.openCb(True)
    for _ in range(3):
        g.NetTcp.update()
        c.tick(c)
    g.NetTcp.update()
    c.reply(c, "HTTP/1.1 503 Busy\r\n\r\n")                         # ohne Content-Length: bis der Server schließt
    g.NetTcp.update()
    assert g.Net.busy is True
    c.onClosed()
    g.NetTcp.update()
    assert g.Net.busy is False and g.Outbox.status("t2").state == "later"
    # zweiter Versuch (vorher geht die Fehler-Diagnose raus): keine Antwort → nach 30 s gescheitert
    g.Outbox.retryAt, g.Outbox.backoff = 0, 2
    g.Outbox.update()
    assert g.CALLS[len(g.CALLS)].path == "/rec/diag"
    g.Outbox.update()
    c2 = g.TCP.conns[2]
    c2.openCb(True)
    for _ in range(3):
        g.NetTcp.update()
        c2.tick(c2)
    g.NetTcp.update()
    g.NOW = g.NOW + 31000
    g.NetTcp.update()
    assert g.Net.busy is False and g.NetTcp.lastError == "keine Antwort"


@pytest.mark.parametrize("how", ["new", "open"])
def test_tcp_open_or_tls_fails_falls_back_to_http(env, how):
    g = env.globals()
    g.TCP.newFails = how == "new"
    g = tcp_send(env, "t3", "q" * 500)
    if how == "open":
        c = g.TCP.conns[1]
        c.openCb(False, "TLS")
        assert c.closed == 1
    assert g.Net.busy is False and g.Outbox["items"][1].noTcp is True
    g.Outbox.update()                                               # gleich noch einmal, jetzt über HTTP
    put = g.CALLS[len(g.CALLS)]
    assert put.method == "PUT" and put.path == "/rec/t3/chunk/0" and len(put.body) == 500
    put.cb(True, 200, "{}")
    g.Outbox.update()
    meta = json.loads(g.CALLS[len(g.CALLS)].body)
    assert meta["client"]["weg"] == "tcp_http"


# ---------- Bedienung: Fenster „Senden“ mit TCP, Systemmenü, Netztest ----------

def test_send_window_shows_real_tcp_progress(app):
    g = app.globals()
    g.Config.uploadTcp = True
    g = record(app)
    assert until(app, "GET").path.startswith("/rec/") and g.CALLS[1].path == "/rec/probe?n=0"   # vorgewärmt
    answer(app, True, 200, json.dumps({"have": [], "status": "uploading"}))
    g.playdate.update()
    c = g.TCP.conns[1]
    c.openCb(True)
    g.SENT_STEP = 10
    g.playdate.update()                                             # schreibt Kopf + Körper (100 B)
    assert c.written > 100
    c.pending = 50                                                  # die Hälfte des Körpers steht noch aus
    data = window(app)
    from test_aufnahme import glyph_count, text_in
    assert text_in(app, data, 3, "TCP 50% · 1/1 KB")
    assert glyph_count(app, data, "bar-8") == 12


def test_system_menu_has_at_most_three_items(app):
    g = app.globals()
    titles = [g.MENU[i].title for i in range(1, len(g.MENU) + 1)]
    assert titles == ["Neu koppeln", "Server ändern", "Netztest"]   # SDK: höchstens drei eigene Einträge


def settle(app):
    """Laufende Anfrage beantworten (Inbox mit tiles-1, sonst leeres JSON)."""
    g = app.globals()
    if not g.Net.busy or not len(g.CALLS):
        return
    last = g.CALLS[len(g.CALLS)]
    if last.path.startswith("/inbox"):
        answer(app, True, 200, json.dumps({"cards": [], "next": 0}), app.table_from({"x-pdc-format": "tiles-1"}))
    else:
        answer(app, True, 200, "{}")


def netztest_run(app):
    g = app.globals()
    run(app, """
      CALLS = {}
      Net.request = function(method, path, body, cb)
        if Net.busy then return false end
        CALLS[#CALLS + 1] = {method = method, path = path, body = body, cb = cb}; Net.busy = true; return true
      end
    """)
    g.Net.busy = False
    g.NOW = 1000
    menu = [g.MENU[i] for i in range(1, len(g.MENU) + 1) if g.MENU[i].title == "Netztest"][0]
    menu.cb()
    assert g.Netztest.active is True
    # HTTP-Antworten mit festen Zeiten: Aufbau 900 ms, 8 KB 1000 ms, 32 KB 1600 ms, 128 KB 4000 ms, ↓ 64 KB 500 ms
    times = {"/rec/probe?n=0": 900, "8192": 1000, "32768": 1600, "131072": 4000, "/rec/probe?n=65536": 500}
    for _ in range(20):
        n = len(g.CALLS)
        g.playdate.update()
        if g.NetTcp.active():
            break
        if len(g.CALLS) == n:
            continue
        last = g.CALLS[len(g.CALLS)]
        key = last.path if last.method == "GET" else str(len(last.body))
        g.NOW = g.NOW + times[key]
        body = "\0" * (65536 if key.endswith("65536") else 0)
        answer(app, True, 200, body if last.method == "GET" else '{"ok":true}')
    # TCP: Aufbau 700 ms, Senden in Schritten, Antwort
    for n in (32768, 131072):
        c = g.TCP.conns[len(g.TCP.conns)]
        g.NOW = g.NOW + 700
        c.openCb(True)
        g.SENT_STEP = n // 4
        for _ in range(12):
            g.NOW = g.NOW + 250
            c.tick(c)
            g.playdate.update()
            if g.NetTcp.progress() == 1:
                break
        c.reply(c, "HTTP/1.1 200 OK\r\nContent-Length: 11\r\n\r\n{\"ok\":true}")
        g.playdate.update()
    g.playdate.update()   # Spec 049: Schritt 9, C-Netztest (hier ohne C-Teil: sofort „ohne C“)
    return g


def test_netztest_sequence_posts_two_diag_lines(app):
    g = netztest_run(app)
    assert g.Netztest.running is False
    paths = [c.method + " " + c.path + ("" if c.method == "GET" else f" {len(c.body or '')}") for c in calls(g)
             if not c.path.startswith("/inbox")]
    assert paths[:5] == ["GET /rec/probe?n=0", "PUT /rec/probe 8192", "PUT /rec/probe 32768",
                         "PUT /rec/probe 131072", "GET /rec/probe?n=65536"]
    assert [len(g.TCP.conns[i].data(g.TCP.conns[i]).split("\r\n\r\n", 1)[1]) for i in (1, 2)] == [32768, 131072]
    for _ in range(4):
        settle(app)
        g.playdate.update()
    diags = [json.loads(c.body) for c in calls(g) if c.path == "/rec/diag"]
    assert [d["why"] for d in diags] == ["netztest", "netztest2"]
    for d in diags:
        assert len(d) <= 8 and all(KEY.fullmatch(k) for k in d)
        assert all(isinstance(v, int) for k, v in d.items() if k not in ("why", "weg"))
    a, b = diags
    assert a["http_conn"] == 900 and a["down_kbps"] == 1280                     # 64 KB in 0,5 s
    assert b["http8"] == 80 and a["http128"] == 320                            # 8 KB/s bzw. 32 KB/s
    assert a["http_kbps"] == 400 and b["http_fix"] == 800                      # 120 KB in 3 s; 1000 − 8/40 s
    assert a["tcp_conn"] == 700 and a["tcp_kbps"] > 0 and a["tcp128"] > 0 and b["tcp32"] > 0
    assert b["wlan_ms"] == 0 and b["weg"] == "http"


def test_netztest_window_and_a_toggles_tcp(app):
    g = netztest_run(app)
    data = window(app)
    assert data is not None and len(data) == 30 * 15   # Spec 049: C-Zeile, 15 Zeilen = ganze Höhe
    from test_aufnahme import text_in
    title = [g.Tiles.index(i | 0x1000) for i in app.from_lua(g.Tiles.text("Netztest", True))]
    assert data[32:32 + len(title)] == title and text_in(app, data, 1, "9/9", inv=True)
    assert text_in(app, data, 4, "HTTP Aufbau".ljust(20) + "900 ms")
    assert text_in(app, data, 7, "HTTP netto".ljust(17) + "40.0 KB/s")
    assert text_in(app, data, 12, "C ↑ 128 KB".ljust(20) + "ohne C")
    assert text_in(app, data, 13, "Weg HTTP · A: TCP · B: zu")
    g.playdate.AButtonUp()
    assert g.Config.uploadTcp is True and g.playdate.datastore.read("settings").uploadTcp is True
    assert text_in(app, window(app), 13, "Weg TCP · A: HTTP · B: zu")
    g.playdate.BButtonDown()
    g.playdate.BButtonUp()
    assert g.Netztest.active is False and window(app) is None


# ---------- Nachtrag: gehaltene Verbindung, Vorwärmen, post_ms ----------

def test_all_recordings_over_one_connection_then_held_60s_and_closed(env):
    """Alle offenen Aufnahmen über dieselbe Verbindung (echtes Net mit HTTP-Attrappe), danach 60 s halten,
    dann aktiv schließen."""
    g = env.globals()
    for rid in ("a1", "a2"):
        g.FILES[f"rec/{rid}.raw"] = "r" * 300
        g.Outbox.addRecording(rid, 300, 8820)
    for _ in range(12):
        g.NOW = g.NOW + 500
        g.Outbox.update()
        if not g.Net.busy:
            continue
        c = g.HTTP.conns[len(g.HTTP.conns)]
        last = c.requests[len(c.requests)]
        c.respond(c, 200, json.dumps({"have": [], "status": "uploading"}) if last.method == "GET" else "{}")
    assert len(g.Outbox["items"]) == 0 and g.Net.opened == 1 and len(g.HTTP.conns[1].requests) == 6
    c = g.HTTP.conns[1]
    t = g.NOW
    g.NOW = t + 50000
    g.Net.update()
    assert c.closed == 0 and g.Net.connected() is True              # nach dem Leeren: bis 60 s offen
    g.NOW = t + 61000
    g.Net.update()
    assert c.closed == 1 and g.Net.connected() is False             # dann zu (Akku)
    # ohne hold gilt wieder 20 s
    g.Net.request("GET", "/x", None, env.rt.eval("function() end"))
    c2 = g.HTTP.conns[2]
    c2.respond(c2, 200, "{}")
    g.NOW = g.NOW + 21000
    g.Net.update()
    assert c2.closed == 1


def test_prewarm_during_recording_pings_every_20s_never_while_busy(app):
    g = app.globals()
    run(app, """
      CALLS = {}
      Net.request = function(method, path, body, cb)
        if Net.busy then return false end
        CALLS[#CALLS + 1] = {method = method, path = path, cb = cb}; Net.busy = true; return true
      end
    """)
    g.Net.busy = False
    g.NOW = 1000
    g.playdate.BButtonDown()
    g.NOW = 1500
    g.playdate.update()
    assert g.Recorder.recording is True
    g.playdate.BButtonUp()
    g.playdate.update()
    assert [c.path for c in calls(g)] == ["/rec/probe?n=0"]         # Aufbau gleich beim Start
    g.NOW = 2000
    answer(app, True, 200, "")
    for t in (5000, 15000, 21000):
        g.NOW = t
        g.playdate.update()
    assert len(g.CALLS) == 1                                        # warm: erst nach 20 s wieder
    g.NOW = 22100
    g.playdate.update()
    assert len(g.CALLS) == 2 and g.CALLS[2].path == "/rec/probe?n=0"
    g.NOW = 23000
    g.playdate.update()
    assert len(g.CALLS) == 2                                        # Platz belegt: kein zweiter Ping


def test_done_reports_post_ms_from_end_of_recording(env):
    g = capture(env)
    g.FILES["rec/p1.raw"] = "p" * 200
    g.NOW = 10000
    g.Outbox.addRecording("p1", 200, 8820, 9000)                    # Aufnahme endete bei 9 s
    meta = None
    for _ in range(3):
        g.NOW = g.NOW + 700
        g.Outbox.update()
        c = g.CALLS[len(g.CALLS)]
        if c.path.endswith("/done"):
            meta = json.loads(c.body)
            break
        c.cb(True, 200, json.dumps({"have": [], "status": "uploading"}) if c.method == "GET" else "{}")
    assert meta["client"]["post_ms"] == 10000 + 3 * 700 - 9000 and len(meta["client"]) <= 8


# ---------- Spec 049: C-Netztest als Schritt 9 ----------

def test_netztest_c_step_runs_via_opusrec_and_reports_netztest_c(app):
    from test_aufnahme import text_in
    run(app, """
      CNET = {}
      opusrec = {
        nettest = function(host, port, ssl, path, token, bytes) CNET.args = {path, bytes}; CNET.st = "run"; return true end,
        nettestResult = function() return CNET.st, 300, 2000, 50, 200, nil, 0 end,
      }
    """)
    g = netztest_run(app)
    assert g.Netztest.running is True and g.CNET.args[1] == "/rec/probe" and g.CNET.args[2] == 131072
    g.CNET.st = "done"
    g.playdate.update()
    assert g.Netztest.running is False
    d = g.Netztest.derive()
    assert d.c_conn == 300 and d.c128 == 640                        # 128 KB in 2 s = 64,0 KB/s
    assert text_in(app, window(app), 12, "C ↑ 128 KB".ljust(17) + "64.0 KB/s")
    for _ in range(6):
        settle(app)
        g.playdate.update()
    diags = [json.loads(c.body) for c in calls(g) if c.path == "/rec/diag"]
    c = [d for d in diags if d["why"] == "netztest_c"]
    assert len(c) == 1 and c[0]["c_conn"] == 300 and c[0]["c_kbps"] == 524 and len(c[0]) <= 8
    assert [d["why"] for d in diags if d["why"] != "netztest_c"] == ["netztest", "netztest2"]
