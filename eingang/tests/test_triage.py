"""Triage: Aufruf, Prüfung, Rückfall, Verbrauch (contracts/triage.md)."""
import json

from conftest import SERVER, Runner, make_cfg

from pocket_eingang import triage


def entry(q, t="Morgen um 10 Uhr Zahnarzt?"):
    q.submit(SERVER, {"art": "text", "id": "t1", "text": t})
    return q.row("t1")


GOOD = {"thema": "Gesundheit", "projekt": None, "art": "termin", "dringlichkeit": "normal",
        "ziel_rolle": "concierge", "kurz": "Zahnarzt morgen 10 Uhr"}


def envelope(obj=None, result=None, usage=True):
    env = {"type": "result", "is_error": False, "result": result if result is not None else ""}
    if obj is not None:
        env["structured_output"] = obj
    if usage:
        env["usage"] = {"input_tokens": 900, "output_tokens": 40, "cache_read_input_tokens": 0}
        env["total_cost_usd"] = 0.0011
        env["modelUsage"] = {"claude-haiku-5-5": {}}
    return json.dumps(env)


def test_gueltig_mit_verbrauch(make, tmp_path):
    q = make()
    run = Runner(envelope(GOOD))
    res, how = triage.classify(q.cfg, entry(q), ["allgemein"], run=run)
    assert how == "triage" and res["thema"] == "Gesundheit" and res["art"] == "termin"
    cmd, stdin = run.calls[0]
    assert cmd[:2] == ["claude", "-p"] and "--model" in cmd and "claude-haiku-5-5" in cmd
    assert cmd[cmd.index("--tools") + 1] == "" and "--no-session-persistence" in cmd
    assert "Zahnarzt" not in " ".join(cmd) and "Zahnarzt" in stdin       # Inhalt nur per stdin
    line = json.loads(q.cfg.usage_file.read_text().splitlines()[0])
    assert line["model"] == "claude-haiku-5-5" and line["usage"]["input_tokens"] == 900
    assert "Zahnarzt" not in q.cfg.usage_file.read_text()


def test_result_text_mit_fences(make):
    q = make()
    run = Runner(envelope(result="Hier:\n```json\n" + json.dumps(GOOD) + "\n```"))
    res, how = triage.classify(q.cfg, entry(q), [], run=run)
    assert how == "triage" and res["kurz"] == "Zahnarzt morgen 10 Uhr"


def test_kaputt_und_fehler_ergeben_rueckfall(make):
    q = make()
    for out, rc in (("kein json", 0), (envelope(result="nur Text"), 0), (envelope(GOOD), 1)):
        res, how = triage.classify(q.cfg, entry(q), [], run=Runner(out, rc))
        assert how == "rueckfall" and res["thema"] == "allgemein" and res["art"] == "frage"


def test_felder_einzeln_geprueft(make):
    q = make()
    bad = dict(GOOD, art="quatsch", ziel_rolle="fremd", dringlichkeit="sehr")
    res, how = triage.classify(q.cfg, entry(q, "dringend: Steuer abgeben"), [], run=Runner(envelope(bad)))
    assert how == "triage" and res["ziel_rolle"] == "concierge" and res["art"] == "aufgabe"
    assert res["dringlichkeit"] == "dringend" and res["thema"] == "Gesundheit"


def test_zeitueberschreitung(make):
    import subprocess

    q = make()

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1)
    res, how = triage.classify(q.cfg, entry(q), [], run=slow)
    assert how == "rueckfall"


def test_eigener_befehl(tmp_path):
    cfg = make_cfg(tmp_path, triage_cmd=["/bin/echo", "x"])
    assert triage.command(cfg) == ["/bin/echo", "x"]


def test_regeln():
    assert triage.rule_art("Wie spät ist es?") == "frage"
    assert triage.rule_art("Idee: ein Garten") == "idee"
    assert triage.rule_art("Am Montag Termin beim Amt") == "termin"
    assert triage.fallback("sofort anrufen")["dringlichkeit"] == "dringend"
