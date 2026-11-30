"""Triage (Spec 024, contracts/triage.md): Einordnung mit einem kleinen Modell, geprüft, mit Rückfall.

Der Aufruf geht über ``claude -p`` ohne Werkzeuge, ohne MCP und ohne gespeicherte Sitzung; die Eingabe kommt
per stdin (nicht in die Prozessliste). Die Ausgabe wird immer gegen das Schema geprüft. Was nicht passt, wird
je Feld durch Regeln ersetzt; ist gar nichts lesbar, gilt die Rückfall-Einordnung. Der Verbrauch landet als
Zeile in einer eigenen Datei, die ``pocket-quota`` als Rolle ``triage`` zählt (Spec 003).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import time
from pathlib import Path

ARTS = ("idee", "aufgabe", "termin", "frage")
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["thema", "art", "dringlichkeit", "ziel_rolle", "kurz"],
    "properties": {
        "thema": {"type": "string", "maxLength": 40},
        "projekt": {"type": ["string", "null"], "maxLength": 40},
        "art": {"enum": list(ARTS)},
        "dringlichkeit": {"enum": ["normal", "dringend"]},
        "ziel_rolle": {"type": "string", "maxLength": 31},
        "kurz": {"type": "string", "maxLength": 80},
    },
}
PROMPT_FILE = Path(__file__).with_name("triage_prompt.md")
URGENT = re.compile(r"\b(dringend|sofort|asap|eilig|notfall|heute noch)\b", re.I)
DATE = re.compile(r"\b(\d{1,2}\.\d{1,2}\.|\d{1,2}(:\d{2})? ?uhr|morgen|übermorgen|montag|dienstag|mittwoch|"
                  r"donnerstag|freitag|samstag|sonntag|termin|um \d{1,2})\b", re.I)
IDEA = re.compile(r"\b(idee|vielleicht|könnte man|wäre schön|man müsste)\b", re.I)
FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def short(text: str) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= 80 else t[:79].rstrip() + "…"


def rule_art(text: str) -> str:
    t = (text or "").strip()
    if t.endswith("?"):
        return "frage"
    if DATE.search(t):
        return "termin"
    if IDEA.search(t):
        return "idee"
    return "aufgabe"


def fallback(text: str, concierge: str = "concierge") -> dict:
    return {"thema": "allgemein", "projekt": None, "art": rule_art(text),
            "dringlichkeit": "dringend" if URGENT.search(text or "") else "normal",
            "ziel_rolle": concierge, "kurz": short(text)}


def rules(art: str, text: str, meta: dict, concierge: str = "concierge") -> dict:
    """Einordnung ohne Modell für Interaktionen und Nachträge."""
    theme = "erinnerungen" if art == "nachtrag" else (str(meta.get("thema") or "").strip() or "allgemein")
    return {"thema": theme, "projekt": None, "art": "aufgabe", "dringlichkeit": "normal",
            "ziel_rolle": concierge, "kurz": short(text)}


def validate(raw, text: str, roles: list[str], concierge: str = "concierge") -> tuple[dict, bool]:
    """(Ergebnis, vollständig gültig?). raw ist das Objekt aus der Modellausgabe (oder etwas anderes)."""
    base = fallback(text, concierge)
    if not isinstance(raw, dict):
        return base, False
    ok = True
    out = dict(base)
    theme = raw.get("thema")
    if isinstance(theme, str) and theme.strip() and len(theme) <= 60:
        out["thema"] = theme.strip()[:40]
        out["thema_titel"] = theme.strip()[:40]
    else:
        ok = False
    proj = raw.get("projekt")
    if isinstance(proj, str) and proj.strip():
        out["projekt"] = proj.strip()[:40]
    if raw.get("art") in ARTS:
        out["art"] = raw["art"]
    else:
        ok = False
    if raw.get("dringlichkeit") in ("normal", "dringend"):
        out["dringlichkeit"] = raw["dringlichkeit"]
    else:
        ok = False
    role = raw.get("ziel_rolle")
    if isinstance(role, str) and role in roles:
        out["ziel_rolle"] = role
    else:
        ok = False
    kurz = raw.get("kurz")
    if isinstance(kurz, str) and kurz.strip():
        out["kurz"] = short(kurz)
    else:
        ok = False
    return out, ok


def parse_output(stdout: str):
    """Objekt aus der JSON-Ausgabe von ``claude -p`` (structured_output, sonst result) oder None; dazu die Hülle."""
    try:
        env = json.loads(stdout)
    except (ValueError, TypeError):
        return None, {}
    if not isinstance(env, dict):
        return None, {}
    if env.get("is_error"):
        return None, env
    if isinstance(env.get("structured_output"), dict):
        return env["structured_output"], env
    res = env.get("result")
    if isinstance(res, dict):
        return res, env
    if isinstance(res, str):
        m = FENCE.search(res)
        candidate = m.group(1) if m else res.strip()
        try:
            obj = json.loads(candidate)
            return obj, env
        except ValueError:
            start, end = res.find("{"), res.rfind("}")
            if 0 <= start < end:
                try:
                    return json.loads(res[start:end + 1]), env
                except ValueError:
                    pass
    return None, env


def command(cfg) -> list[str]:
    if cfg.triage_cmd:
        return list(cfg.triage_cmd)
    prompt = PROMPT_FILE.read_text(encoding="utf-8")
    return ["claude", "-p", "--model", cfg.triage_model, "--output-format", "json", "--tools", "",
            "--strict-mcp-config", "--no-session-persistence", "--system-prompt", prompt,
            "--json-schema", json.dumps(SCHEMA, separators=(",", ":"))]


def build_input(cfg, entry, themes: list[str], today: str = "") -> str:
    return json.dumps({
        "heute": today or dt.date.today().isoformat(), "art": entry["art"], "geraet": entry["geraet"] or "",
        "text": (entry["text"] or "")[:2000], "themen": themes[:40], "rollen": cfg.roles,
        "projekte": cfg.projects}, ensure_ascii=False)


def record_usage(cfg, env: dict, now: float) -> None:
    usage = env.get("usage") if isinstance(env.get("usage"), dict) else None
    if not usage:
        return
    keep = {k: usage[k] for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                  "cache_read_input_tokens") if isinstance(usage.get(k), (int, float))}
    models = env.get("modelUsage") if isinstance(env.get("modelUsage"), dict) else {}
    model = next(iter(models), None) or cfg.triage_model
    line = {"ts": round(now, 3), "model": str(model)[:60], "usage": keep}
    if isinstance(env.get("total_cost_usd"), (int, float)):
        line["cost_usd"] = env["total_cost_usd"]
    try:
        cfg.usage_file.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg.usage_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    except OSError:
        pass


def classify(cfg, entry, themes: list[str], run=subprocess.run, clock=time.time) -> tuple[dict, str]:
    """(Ergebnis, Art der Einordnung: triage | rueckfall)."""
    text = entry["text"] or ""
    try:
        cfg.triage_dir.mkdir(parents=True, exist_ok=True)
        r = run(command(cfg), input=build_input(cfg, entry, themes), capture_output=True, text=True,
                timeout=cfg.triage_timeout, cwd=str(cfg.triage_dir),
                env={**os.environ, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"})
    except (OSError, subprocess.TimeoutExpired):
        return fallback(text, cfg.concierge_role), "rueckfall"
    obj, env = parse_output(r.stdout or "")
    record_usage(cfg, env, clock())
    if r.returncode != 0 or obj is None:
        return fallback(text, cfg.concierge_role), "rueckfall"
    result, _ok = validate(obj, text, cfg.roles, cfg.concierge_role)
    return result, "triage"
