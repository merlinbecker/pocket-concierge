#!/usr/bin/env python3
"""Quota-Management von Pocket Concierge (Spec 003): Pause, Weck-Reihenfolge, Statistik, Karte.

Nur Standardbibliothek; Aufruf über host/bin/pocket-quota (Befehle: specs/003-quota-management/contracts/cli.md).

Quellen, alle passiv (es wird nichts in Sitzungen getippt):
- Gesprächsverläufe ~/.claude/projects/<Pfad>/**/*.jsonl: Limit-Einträge (resetsAt, rateLimitType) und
  Token-Zahlen je Antwort (message.usage). Das Format ist nicht dokumentiert; jedes Feld wird geprüft.
- Terminaltext nach dem Wecken (vom Watcher übergeben): „You've hit your 5-hour limit · resets 8am (UTC)“.
- Statuszeile von Claude Code (dokumentiert): rate_limits.five_hour/seven_day mit used_percentage, resets_at.

Ausgegeben werden nur Zahlen, Rollen, Auftragsarten und Zeiten, nie Inhalte aus Verläufen oder Aufträgen.
"""
import argparse
import datetime as dt
import fcntl
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

KINDS = ("inbox", "web", "nightly", "remind", "quota")
KIND_LABEL = {"inbox": "Inbox", "web": "Web-Job", "nightly": "Nachtwartung", "remind": "Erinnerung",
              "quota": "Quota-Warnung", "direct": "ohne Auftrag", "eingang": "Eingangs-Triage"}
LIMIT_LABEL = {"five_hour": "5-Stunden-Fenster", "seven_day": "Wochenlimit", "unknown": "Limit unbekannter Art",
               "manual": "von Hand"}
SOURCE_LABEL = {"transcript": "Zeit aus dem Verlauf", "text": "Zeit aus der Meldung", "fallback": "pauschal",
                "manual": "von Hand"}
DAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MONTHS = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                           "nov", "dec"))}
RESET_RE = re.compile(
    r"resets\s+(?:(?P<mon>[A-Za-z]{3})[a-z]*\.?\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?:at\s+)?)?"
    r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?\s*(?:\((?P<tz>[A-Za-z0-9_+/:-]+)\))?", re.I)
JOB_RE = re.compile(r"\(Job ([A-Za-z0-9_-]{1,40})[,)]")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
MAX_RESET_AHEAD = 8 * 86400


# --- Konfiguration -------------------------------------------------------------------

def env_num(name, default, lo=None, hi=None):
    raw = os.environ.get(name, "")
    try:
        v = float(raw) if raw.strip() else float(default)
    except ValueError:
        v = float(default)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        v = float(default)
    return v


def parse_pairs(raw, default):
    out = dict(default)
    for part in (raw or "").replace(",", " ").split():
        if "=" in part:
            k, v = part.split("=", 1)
            try:
                out[k.strip().lower()] = float(v)
            except ValueError:
                pass
    return out


class Config:
    def __init__(self):
        self.home = os.environ.get("POCKET_CONCIERGE_HOME") or os.path.expanduser("~")
        self.roles = [r for r in os.environ.get("POCKET_CONCIERGE_ROLES", "").split() if NAME_RE.match(r)]
        self.state = os.path.join(self.home, ".local", "state", "pocket-concierge")
        self.qdir = os.path.join(self.state, "quota")
        self.pause_file = os.path.join(self.state, "paused-until")
        self.projects = os.environ.get("POCKET_QUOTA_PROJECTS") or os.path.join(self.home, ".claude", "projects")
        self.safety = env_num("POCKET_QUOTA_SAFETY", 120, 0, 3600)
        self.backoff = env_num("LIMIT_BACKOFF", 3600, 60, 86400)
        self.warn = env_num("POCKET_QUOTA_WARN", 80, 1, 100)
        self.save = env_num("POCKET_QUOTA_SAVE", 95, 1, 100)
        self.nightly_budget = env_num("POCKET_QUOTA_NIGHTLY_BUDGET", 3, 0.1, 100)
        self.nightly_max = env_num("POCKET_QUOTA_NIGHTLY_MAX_MINUTES", 45, 1, 600)
        self.card = os.environ.get("POCKET_QUOTA_CARD", "1") == "1"
        self.weights = parse_pairs(os.environ.get("POCKET_QUOTA_WEIGHTS"),
                                   {"input": 1, "cache_write": 1.25, "cache_read": 0.1, "output": 5})
        self.factors = parse_pairs(os.environ.get("POCKET_QUOTA_MODEL_FACTORS"),
                                   {"opus": 1, "sonnet": 0.6, "haiku": 0.2})
        self.pattern = re.compile(os.environ.get("POCKET_QUOTA_LIMIT_PATTERN")
                                  or r"hit your [^\n]*limit|usage limit|limit reached", re.I)
        self.inbox_cmd = os.environ.get("POCKET_QUOTA_INBOX_CMD", "pocket-inbox")
        self.card_cmd = os.environ.get("POCKET_QUOTA_CARD_CMD", "pocket-card")
        # Triage der Eingangs-Queue (Spec 024): eigener Verbrauch ohne Gesprächsverlauf, als Rolle „triage“
        self.triage_usage = (os.environ.get("POCKET_QUOTA_TRIAGE_USAGE")
                             or os.path.join(self.state, "eingang-triage.jsonl"))
        tz = os.environ.get("POCKET_CONCIERGE_TZ") or "Europe/Berlin"
        self.tzname = tz
        self.tz = get_tz(tz) or get_tz("UTC") or dt.timezone.utc


def get_tz(name):
    if not name:
        return None
    if name.upper() in ("UTC", "GMT", "Z"):
        return dt.timezone.utc
    if ZoneInfo is None or not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", name):
        return None
    try:
        return ZoneInfo(name)
    except Exception:
        return None


def now():
    raw = os.environ.get("POCKET_QUOTA_NOW", "")
    return float(raw) if re.fullmatch(r"\d+(\.\d+)?", raw) else time.time()


def log(msg):
    print(f"[pocket-quota] {msg}", file=sys.stderr)


def show(cfg, t):
    d = dt.datetime.fromtimestamp(t, cfg.tz)
    return f"{DAYS[d.weekday()]} {d:%d.%m. %H:%M}"


def hm(cfg, t):
    return dt.datetime.fromtimestamp(t, cfg.tz).strftime("%H:%M")


def iso_ts(raw):
    if not isinstance(raw, str):
        return None
    try:
        return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# --- Dateien -------------------------------------------------------------------------

def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def write_atomic(path, text):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


@contextmanager
def locked(cfg):
    os.makedirs(cfg.qdir, exist_ok=True)
    with open(os.path.join(cfg.qdir, ".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.path = os.path.join(cfg.qdir, "state.json")
        self.scan_path = os.path.join(cfg.qdir, "scan.json")
        self.data = read_json(self.path, {})
        self.scan = read_json(self.scan_path, {})
        self.scan.setdefault("files", {})
        self.scan.setdefault("roles", {})

    def save(self):
        write_atomic(self.path, json.dumps(self.data, indent=1, sort_keys=True) + "\n")
        write_atomic(self.scan_path, json.dumps(self.scan, sort_keys=True) + "\n")
        pause = self.data.get("pause")
        if pause:
            write_atomic(self.cfg.pause_file, f"{int(pause['until'])}\n")

    def role(self, role):
        return self.scan["roles"].setdefault(role, {})


# --- Limit-Meldungen ---------------------------------------------------------------

def limit_kind(text, rate_type=None):
    if isinstance(rate_type, str):
        if rate_type == "five_hour":
            return "five_hour"
        if rate_type.startswith("seven_day"):
            return "seven_day"
    t = (text or "").lower()
    if "5-hour" in t or "session limit" in t or "five" in t:
        return "five_hour"
    if "weekly" in t or "opus limit" in t or "sonnet limit" in t or "fable limit" in t:
        return "seven_day"
    return "unknown"


def parse_reset(text, ref, local_tz):
    """Reset-Zeit aus „resets 8am (UTC)“, „resets 6:20pm (UTC)“, „resets Dec 3, 9am (Europe/Berlin)“."""
    for m in reversed(list(RESET_RE.finditer(text or ""))):
        h = int(m.group("h"))
        mi = int(m.group("m") or 0)
        ap = (m.group("ap") or "").lower()
        if not ap and m.group("m") is None:
            continue
        if ap:
            if not 1 <= h <= 12:
                continue
            h = h % 12 + (12 if ap == "pm" else 0)
        if h > 23 or mi > 59:
            continue
        tz = get_tz(m.group("tz")) or local_tz
        base = dt.datetime.fromtimestamp(ref, tz)
        try:
            if m.group("mon"):
                mon = MONTHS.get(m.group("mon").lower()[:3])
                if not mon:
                    continue
                cand = base.replace(month=mon, day=int(m.group("day")), hour=h, minute=mi, second=0, microsecond=0)
                if cand.timestamp() < ref - 86400:
                    cand = cand.replace(year=cand.year + 1)
            else:
                cand = base.replace(hour=h, minute=mi, second=0, microsecond=0)
                if cand.timestamp() <= ref:
                    cand = cand + dt.timedelta(days=1)
        except ValueError:
            continue
        return cand.timestamp()
    return None


def message_text(obj):
    msg = obj.get("message")
    if not isinstance(msg, dict):
        return ""
    content = msg.get("content")
    if isinstance(content, str):
        return content[:500]
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict) and isinstance(c.get("text"), str))[:500]
    return ""


def limit_info(obj, pattern):
    """(reset, kind, text) für einen Limit-Eintrag im Verlauf, sonst None."""
    if obj.get("type") != "assistant":
        return None
    ql = obj.get("quotaLimits") if isinstance(obj.get("quotaLimits"), dict) else {}
    params = obj.get("apiErrorParams") if isinstance(obj.get("apiErrorParams"), dict) else {}
    info = params.get("rate_limit_info") if isinstance(params.get("rate_limit_info"), dict) else {}
    text = message_text(obj)
    is_limit = obj.get("apiError") == "usage_limit_reached" or (
        obj.get("error") == "rate_limit" and (ql.get("status") == "rejected" or bool(pattern.search(text))))
    if not is_limit:
        return None
    reset = None
    for src in (ql, info):
        v = src.get("resetsAt")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 1e9:
            reset = float(v)
            break
    rtype = ql.get("rateLimitType") or info.get("rateLimitType")
    return reset, limit_kind(text, rtype), text


def is_reply(obj):
    if obj.get("type") != "assistant" or obj.get("isApiErrorMessage"):
        return False
    msg = obj.get("message")
    return isinstance(msg, dict) and isinstance(msg.get("usage"), dict) and msg.get("model") not in (None, "<synthetic>")


def project_dir(cfg, role):
    return os.path.join(cfg.projects, re.sub(r"[^A-Za-z0-9]", "-", os.path.join(cfg.home, "roles", role)))


def transcripts(cfg, role):
    d = project_dir(cfg, role)
    files = glob.glob(os.path.join(d, "*.jsonl")) + glob.glob(os.path.join(d, "*", "subagents", "*.jsonl"))
    return sorted(files)


def apply_pause(cfg, st, t_now, until, kind, role, source, reset=None):
    """Pause setzen oder verlängern, nie verkürzen. True, wenn sich etwas geändert hat."""
    if until <= t_now:
        return False
    cur = st.data.get("pause")
    if cur and cur.get("until", 0) > t_now and cur["until"] >= until:
        return False
    st.data["pause"] = {"until": int(until), "kind": kind, "role": role, "source": source,
                        "reset": int(reset) if reset else None, "since": int(t_now), "resumed": False}
    log(f"Pause bis {show(cfg, until)} ({LIMIT_LABEL.get(kind, kind)}, {role}, {SOURCE_LABEL.get(source, source)})")
    return True


def pause_for(cfg, t_now, ts, reset, text):
    """(until, source) für ein erkanntes Limit."""
    if reset is None:
        reset = parse_reset(text, ts or t_now, cfg.tz)
        source = "text" if reset else "fallback"
    else:
        source = "transcript"
    if reset is not None and (reset < (ts or t_now) - 60 or reset > t_now + MAX_RESET_AHEAD):
        log(f"Reset-Zeit unplausibel ({int(reset)}), pauschale Pause")
        reset, source = None, "fallback"
    if reset is None:
        return (ts or t_now) + cfg.backoff, "fallback", None
    return reset + cfg.safety, source, reset


def scan(cfg, st, t_now):
    """Neue Verlaufszeilen lesen. Gibt die Rollen mit neu erkanntem Limit zurück."""
    hit = []
    seen = set()
    for role in cfg.roles:
        r = st.role(role)
        for path in transcripts(cfg, role):
            seen.add(path)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            ent = st.scan["files"].setdefault(path, {"pos": 0})
            pos = ent.get("pos", 0)
            if size < pos:
                pos = 0
            if size == pos:
                continue
            try:
                with open(path, "rb") as f:
                    f.seek(pos)
                    chunk = f.read()
            except OSError:
                continue
            end = chunk.rfind(b"\n")
            if end < 0:
                continue
            ent["pos"] = pos + end + 1
            for line in chunk[: end + 1].splitlines():
                if b'"assistant"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                ts = iso_ts(obj.get("timestamp")) or t_now
                info = limit_info(obj, cfg.pattern)
                if info:
                    reset, kind, text = info
                    if ts > r.get("last_limit", 0):
                        r["last_limit"] = ts
                        r["limit_source"] = "transcript"
                    until, source, reset = pause_for(cfg, t_now, ts, reset, text)
                    if apply_pause(cfg, st, t_now, until, kind, role, source, reset):
                        hit.append(role)
                elif is_reply(obj) and ts > r.get("last_reply", 0):
                    r["last_reply"] = ts
    for path in list(st.scan["files"]):
        if path not in seen and not os.path.exists(path):
            del st.scan["files"][path]
    return hit


def scan_pane(cfg, st, t_now, role, text, before):
    """Terminaltext nach dem Wecken: nur eine neu hinzugekommene Limit-Meldung zählt."""
    lines = [ln for ln in text.splitlines() if cfg.pattern.search(ln)]
    if len(lines) <= before:
        return False
    r = st.role(role)
    if r.get("last_limit", 0) >= t_now - 600 and st.data.get("pause", {}).get("until", 0) > t_now:
        return True  # schon aus dem Verlauf erkannt, genauer
    r["last_limit"] = t_now
    r["limit_source"] = "pane"
    last = lines[-1]
    until, source, reset = pause_for(cfg, t_now, t_now, None, last)
    apply_pause(cfg, st, t_now, until, limit_kind(last), role, source, reset)
    return True


def interrupted(cfg, st):
    """Rolle → Zeitpunkt der Unterbrechung (Limit ohne spätere Antwort und ohne Anstoß danach)."""
    out = {}
    wakes = st.data.get("continued", {})
    for role in cfg.roles:
        r = st.role(role)
        ll = r.get("last_limit", 0)
        if ll and ll > r.get("last_reply", 0) and ll > wakes.get(role, 0):
            out[role] = ll
    return out


# --- Aufträge -----------------------------------------------------------------------

def read_header(path):
    head = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            first = f.readline()
            if first.strip() != "---":
                return head
            for _ in range(30):
                line = f.readline()
                if not line or line.strip() == "---":
                    break
                if ":" in line:
                    k, v = line.split(":", 1)
                    head[k.strip()] = v.split("#", 1)[0].strip()
    except OSError:
        pass
    return head


def job_kind(head):
    k = head.get("kind", "")
    if k in KINDS:
        return k
    return "web" if head.get("from") == "web" else "inbox"


def inbox_dir(cfg, role):
    return os.path.join(cfg.home, "roles", role, "inbox")


def jobs(cfg, role):
    """Aufträge mit Zeitfenster: (start, ende oder None, art, priorität, ordner)."""
    out = []
    base = inbox_dir(cfg, role)
    for sub in ("", "done", "parked"):
        for path in glob.glob(os.path.join(base, sub, "*.md")):
            head = read_header(path)
            try:
                stt = os.stat(path)
            except OSError:
                continue
            start = iso_ts(head.get("created")) or stt.st_mtime
            end = None if sub == "" else max(stt.st_ctime, start)
            out.append({"start": start, "end": end, "kind": job_kind(head), "priority": head.get("priority", "normal"),
                        "dir": sub or "open", "path": path, "park": head.get("park_reason", "")})
    return out


def pending(cfg, role):
    return [j for j in jobs(cfg, role) if j["dir"] == "open"]


# --- Stufen -------------------------------------------------------------------------

def usage_now(cfg, t_now):
    """Neuester Stand der Statuszeile über alle Rollen; abgelaufene Fenster gelten als unbekannt."""
    best = None
    for path in glob.glob(os.path.join(cfg.qdir, "rate-*.json")):
        snap = read_json(path, {})
        if isinstance(snap.get("ts"), (int, float)) and (best is None or snap["ts"] > best["ts"]):
            best = snap
    if not best:
        return {}
    out = {"ts": best["ts"], "age": max(0, int(t_now - best["ts"]))}
    for k in ("five_hour", "seven_day"):
        w = best.get(k)
        if isinstance(w, dict) and isinstance(w.get("pct"), (int, float)) and isinstance(w.get("resets_at"), (int, float)):
            if w["resets_at"] > t_now:
                out[k] = {"pct": float(w["pct"]), "resets_at": int(w["resets_at"])}
    return out


def stage(cfg, usage):
    wk = usage.get("seven_day")
    if not wk:
        return "unknown"
    if wk["pct"] >= cfg.save:
        return "save"
    if wk["pct"] >= cfg.warn:
        return "warn"
    return "normal"


def active_pause(st, t_now):
    p = st.data.get("pause")
    return p if p and p.get("until", 0) > t_now else None


def mode(cfg, st, t_now):
    if active_pause(st, t_now):
        return "paused"
    return "save" if stage(cfg, usage_now(cfg, t_now)) == "save" else "normal"


# --- Verbrauch ----------------------------------------------------------------------

def weight(cfg, model, u):
    def n(k):
        v = u.get(k)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0.0
    w = cfg.weights
    raw = (w.get("input", 1) * n("input_tokens") + w.get("cache_write", 1.25) * n("cache_creation_input_tokens")
           + w.get("cache_read", 0.1) * n("cache_read_input_tokens") + w.get("output", 5) * n("output_tokens"))
    factor = 1.0
    for name, f in cfg.factors.items():
        if name in (model or "").lower():
            factor = f
            break
    return raw * factor


def replies(cfg, role, since):
    """Antworten einer Rolle seit `since`: {id: (ts, gewicht, unteragent)}; je message.id einmal."""
    out = {}
    for path in transcripts(cfg, role):
        try:
            if os.path.getmtime(path) < since:
                continue
            f = open(path, "rb")
        except OSError:
            continue
        sub = os.sep + "subagents" + os.sep in path
        with f:
            for line in f:
                if b'"usage"' not in line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict) or not is_reply(obj):
                    continue
                ts = iso_ts(obj.get("timestamp"))
                if ts is None or ts < since:
                    continue
                msg = obj["message"]
                mid = msg.get("id") or obj.get("requestId") or obj.get("uuid") or f"{path}:{ts}"
                out[f"{path}|{mid}" if sub else mid] = (ts, weight(cfg, msg.get("model"), msg["usage"]), sub)
    return out


def assign(job_list, ts):
    best = None
    for j in job_list:
        if j["start"] <= ts and (j["end"] is None or ts <= j["end"] + 60):
            if best is None or j["start"] > best["start"]:
                best = j
    return best["kind"] if best else "direct"


def triage_rows(cfg, since):
    """Verbrauch der Eingangs-Triage (Spec 024): JSON-Zeilen {ts, model, usage}, keine Inhalte."""
    rows = []
    try:
        f = open(cfg.triage_usage, encoding="utf-8")
    except OSError:
        return rows
    with f:
        for line in f:
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if not isinstance(obj, dict) or not isinstance(obj.get("usage"), dict):
                continue
            ts = obj.get("ts")
            if not isinstance(ts, (int, float)) or isinstance(ts, bool) or ts < since:
                continue
            rows.append(("triage", float(ts), weight(cfg, str(obj.get("model") or "haiku"), obj["usage"]), False,
                         "eingang"))
    return rows


def collect(cfg, t_now, days):
    since = t_now - days * 86400
    rows = []
    for role in cfg.roles:
        jl = jobs(cfg, role)
        for ts, w, sub in replies(cfg, role, since).values():
            rows.append((role, ts, w, sub, assign(jl, ts)))
    rows += triage_rows(cfg, since)
    return rows, since


def pct(part, total):
    return round(100.0 * part / total, 1) if total else 0.0


def stats(cfg, t_now, days):
    rows, since = collect(cfg, t_now, days)
    total = sum(r[2] for r in rows)
    roles, kinds, day, rk, weeks, count, subw = {}, {}, {}, {}, {}, {}, {}
    for role, ts, w, sub, kind in rows:
        roles[role] = roles.get(role, 0) + w
        count[role] = count.get(role, 0) + 1
        if sub:
            subw[role] = subw.get(role, 0) + w
        kinds[kind] = kinds.get(kind, 0) + w
        d = dt.datetime.fromtimestamp(ts, cfg.tz)
        dd = day.setdefault(d.strftime("%Y-%m-%d"), {})
        dd[role] = dd.get(role, 0) + w
        iso = d.isocalendar()
        wk = f"{iso[0]}-W{iso[1]:02d}"
        weeks[wk] = weeks.get(wk, 0) + w
        rk[(role, kind)] = rk.get((role, kind), 0) + w
    return {
        "estimate": True, "days": days, "unit": "gewichtete Token (Schätzung)",
        "from": int(since), "to": int(t_now), "total": round(total, 1),
        "attribution": "Zeitfenster vom Anlegen eines Auftrags bis zum Verschieben nach done/ oder parked/ (geschätzt)",
        "roles": [{"role": r, "weight": round(w, 1), "share": pct(w, total), "replies": count[r],
                   "subagents_share": pct(subw.get(r, 0), w)} for r, w in sorted(roles.items(), key=lambda x: -x[1])],
        "kinds": [{"kind": k, "label": KIND_LABEL[k], "weight": round(w, 1), "share": pct(w, total)}
                  for k, w in sorted(kinds.items(), key=lambda x: -x[1])],
        "days_detail": [{"day": d, "weight": round(sum(v.values()), 1), "share": pct(sum(v.values()), total),
                         "roles": {r: round(x, 1) for r, x in v.items()}} for d, v in sorted(day.items())],
        "weeks": [{"week": k, "weight": round(w, 1), "share": pct(w, total)} for k, w in sorted(weeks.items())],
        "role_kind": [{"role": r, "kind": k, "weight": round(w, 1), "share": pct(w, total)}
                      for (r, k), w in sorted(rk.items(), key=lambda x: -x[1])],
    }


def shares_line(s, n=4):
    return ", ".join(f"{r['role']} {r['share']:.0f} %" for r in s["roles"][:n])


def kinds_line(s, n=3):
    return ", ".join(f"{k['label']} {k['share']:.0f} %" for k in s["kinds"][:n])


def print_stats(cfg, s, usage):
    print(f"Verbrauch der letzten {s['days']} Tage (Schätzung aus den Gesprächsverläufen, nur Anteile)")
    if not s["total"]:
        print("  keine Daten")
    else:
        print("\nJe Rolle:")
        for r in s["roles"]:
            sub = f", davon Unteragenten {r['subagents_share']:.0f} %" if r["subagents_share"] else ""
            print(f"  {r['role']:<14} {r['share']:5.1f} %   ({r['replies']} Antworten{sub})")
        print("\nJe Auftragsart:")
        for k in s["kinds"]:
            print(f"  {k['label']:<14} {k['share']:5.1f} %")
        print("\nJe Rolle und Art (größte zuerst):")
        for x in s["role_kind"][:8]:
            print(f"  {x['role']:<14} {KIND_LABEL[x['kind']]:<14} {x['share']:5.1f} %")
        print("\nJe Tag:")
        for d in s["days_detail"]:
            parts = ", ".join(f"{r} {pct(w, s['total']):.0f} %" for r, w in sorted(d["roles"].items(), key=lambda x: -x[1]))
            print(f"  {d['day']}  {d['share']:5.1f} %   {parts}")
        if len(s["weeks"]) > 1:
            print("\nJe Woche:")
            for w in s["weeks"]:
                print(f"  {w['week']}  {w['share']:5.1f} %")
        print(f"\nZuordnung: {s['attribution']}.")
    wk = usage.get("seven_day")
    if wk:
        print(f"Echter Wochen-Stand: {wk['pct']:.0f} % (Statuszeile von Claude Code, Reset {show(cfg, wk['resets_at'])})")
    else:
        print("Echter Wochen-Stand: nicht verfügbar (keine Statuszeilen-Daten)")


# --- Status -------------------------------------------------------------------------

def status_data(cfg, st, t_now):
    usage = usage_now(cfg, t_now)
    p = active_pause(st, t_now)
    s = stats(cfg, t_now, 1)
    return {
        "now": int(t_now), "pause": p, "stage": stage(cfg, usage), "mode": mode(cfg, st, t_now),
        "usage": {"source": "statusline", "age": usage.get("age"),
                  "seven_day": usage.get("seven_day"), "five_hour": usage.get("five_hour")},
        "thresholds": {"warn": cfg.warn, "save": cfg.save},
        "interrupted": sorted(interrupted(cfg, st)),
        "shares_24h": [{"role": r["role"], "share": r["share"]} for r in s["roles"]],
        "estimate": True,
    }


def status_lines(cfg, st, t_now):
    d = status_data(cfg, st, t_now)
    out = []
    p = d["pause"]
    if p:
        out.append(f"Quota-Pause bis {show(cfg, p['until'])} ({LIMIT_LABEL.get(p['kind'], p['kind'])}, "
                   f"ausgelöst von {p.get('role') or '?'}, {SOURCE_LABEL.get(p.get('source'), p.get('source'))})")
    u = d["usage"]
    stage_label = {"normal": "normal", "warn": f"Warnung (ab {cfg.warn:.0f} %)",
                   "save": f"Sparbetrieb (ab {cfg.save:.0f} %): nur dringende Aufträge, keine Nachtwartung",
                   "unknown": "unbekannt"}[d["stage"]]
    if u["seven_day"] or u["five_hour"]:
        parts = []
        if u["seven_day"]:
            parts.append(f"Woche {u['seven_day']['pct']:.0f} % (Reset {show(cfg, u['seven_day']['resets_at'])})")
        if u["five_hour"]:
            parts.append(f"5 h {u['five_hour']['pct']:.0f} % (Reset {hm(cfg, u['five_hour']['resets_at'])})")
        age = u["age"] or 0
        out.append(f"Quota: {', '.join(parts)}, laut Statuszeile, Stand vor {age // 60} min; Stufe {stage_label}")
    else:
        out.append("Quota: Verbrauch nicht verfügbar (keine Statuszeilen-Daten); Stufen und Warnung mangels Daten nicht möglich")
    if d["interrupted"]:
        it = interrupted(cfg, st)
        out.append("Unterbrochen (Anstoß nach dem Reset): " + ", ".join(f"{r} seit {show(cfg, it[r])}" for r in d["interrupted"]))
    if d["shares_24h"]:
        out.append("Anteile 24 h (Schätzung): " + ", ".join(f"{x['role']} {x['share']:.0f} %" for x in d["shares_24h"][:5]))
    return out, d


# --- Karte --------------------------------------------------------------------------

def build_card(cfg, st, t_now):
    usage = usage_now(cfg, t_now)
    p = active_pause(st, t_now)
    s = stats(cfg, t_now, 7)
    els = []
    if p:
        els.append({"t": "icon", "tile": 4})
        els.append({"t": "kv", "k": "Pause bis", "val": show(cfg, p["until"])})
        els.append({"t": "kv", "k": "Grund", "val": LIMIT_LABEL.get(p["kind"], p["kind"])[:20]})
    wk, fh = usage.get("seven_day"), usage.get("five_hour")
    if wk:
        els.append({"t": "bar", "value": round(min(wk["pct"], 100) / 100, 2), "label": f"Woche {wk['pct']:.0f} %"})
        els.append({"t": "kv", "k": "Reset Woche", "val": show(cfg, wk["resets_at"])})
    if fh:
        els.append({"t": "kv", "k": "5 Stunden", "val": f"{fh['pct']:.0f} %, Reset {hm(cfg, fh['resets_at'])}"})
    if not wk and not fh:
        els.append({"t": "text", "s": "Stand: nicht verfügbar"})
    sg = stage(cfg, usage)
    if sg == "save":
        els.append({"t": "text", "s": "*Sparbetrieb*: nur Dringendes"})
    elif sg == "warn":
        els.append({"t": "text", "s": f"_Warnung: Woche über {cfg.warn:.0f} %_"})
    if not s["total"]:
        els.append({"t": "text", "s": "Verbrauch: nicht verfügbar"})
    else:
        els.append({"t": "sep"})
        room = 12 - len(els) - 2
        for r in s["roles"][:max(1, room)]:
            els.append({"t": "bar", "value": round(r["share"] / 100, 2), "label": f"{r['role']} {r['share']:.0f} %"[:40]})
        top = s["role_kind"][0]
        els.append({"t": "text", "s": f"Am meisten: {top['role']}, {KIND_LABEL[top['kind']]}"[:40]})
        els.append({"t": "text", "s": "_Anteile 7 Tage, geschätzt_"})
    return {"v": 1, "title": "Quota", "kind": "status", "key": "quota", "topic": "quota", "elements": els[:12]}


def send_card(cfg, card):
    try:
        r = subprocess.run([cfg.card_cmd, "-"], input=json.dumps(card, ensure_ascii=False), text=True,
                           capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def inbox(cfg, text, priority="normal", kind="quota"):
    cmd = [cfg.inbox_cmd, "--to", "concierge", "--from", "concierge", "--kind", kind]
    if priority == "dringend":
        cmd += ["--priority", "dringend"]
    try:
        r = subprocess.run(cmd + ["-"], input=text, text=True, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


# --- Takt ---------------------------------------------------------------------------

def check_warnings(cfg, st, t_now):
    usage = usage_now(cfg, t_now)
    wk = usage.get("seven_day")
    warned = st.data.setdefault("warned", {})
    for k in [k for k in warned if not k.isdigit() or int(k) < t_now - 86400]:
        del warned[k]
    if not wk:
        return
    key = str(wk["resets_at"])
    done = warned.setdefault(key, [])
    level = "save" if wk["pct"] >= cfg.save else "warn" if wk["pct"] >= cfg.warn else None
    if not level or level in done:
        if not done:
            del warned[key]
        return
    s = stats(cfg, t_now, 7)
    lines = [f"Quota-Warnung (pocket-quota): Wochenlimit bei {wk['pct']:.0f} % laut Statuszeile von Claude Code"
             f" (Stand {show(cfg, usage['ts'])}).",
             f"Reset der Woche: {show(cfg, wk['resets_at'])} ({cfg.tzname})."]
    if s["total"]:
        lines.append(f"Größte Verbraucher der letzten 7 Tage (Schätzung): {shares_line(s, 3)}; nach Art: {kinds_line(s)}.")
    if level == "save":
        lines.append(f"Sparbetrieb ab {cfg.save:.0f} % bis zum Wochen-Reset: Es werden nur dringende Aufträge geweckt, "
                     "die Nachtwartung entfällt, Erinnerungen kommen durch.")
    lines.append("Bitte den Nutzer kurz informieren (Karte: pocket-quota card | pocket-card -) und sparsam verteilen. "
                 "Details: pocket-quota status, pocket-quota stats.")
    if inbox(cfg, "\n".join(lines) + "\n", "dringend" if level == "save" else "normal"):
        done.extend(["warn", "save"] if level == "save" else ["warn"])
        log(f"Warnung an den Concierge: Woche {wk['pct']:.0f} %, Stufe {level}")


def check_nightly(cfg, st, t_now):
    n = st.data.get("nightly")
    if not n:
        return
    if not os.path.exists(os.path.join(inbox_dir(cfg, "concierge"), n.get("file", ""))):
        st.data.pop("nightly", None)
        return
    if n.get("stop_sent"):
        return
    wk = usage_now(cfg, t_now).get("seven_day")
    used = (wk["pct"] - n["start_pct"]) if wk and isinstance(n.get("start_pct"), (int, float)) else None
    minutes = (t_now - n.get("start", t_now)) / 60
    if (used is not None and used >= cfg.nightly_budget) or minutes >= cfg.nightly_max:
        why = (f"{used:.1f} Prozentpunkte des Wochenlimits (Budget {cfg.nightly_budget:g})" if used is not None
               and used >= cfg.nightly_budget else f"{minutes:.0f} Minuten (höchstens {cfg.nightly_max:g})")
        text = (f"Budget der Nachtwartung erreicht: {why}. Bitte jetzt geordnet abschließen: Stand sichern, "
                "Liegengebliebenes in lagebild.md festhalten, den Auftrag Nachtwartung nach inbox/done/ verschieben.\n")
        if inbox(cfg, text, "dringend", "nightly"):
            n["stop_sent"] = True
            log(f"Nachtwartung: Budget erreicht ({why})")


def check_silent(cfg, st, t_now):
    """Geweckt, aber keine Reaktion im Verlauf: Verdacht auf ein unerkanntes Limit (einmal je Tag und Rolle)."""
    wakes = st.data.get("wakes", {})
    told = st.data.setdefault("silent", {})
    if active_pause(st, t_now):
        return
    for role, w in wakes.items():
        if not (t_now - 7200 < w < t_now - 900) or told.get(role, 0) > t_now - 86400:
            continue
        files = transcripts(cfg, role)
        latest = max((os.path.getmtime(f) for f in files if os.path.exists(f)), default=0)
        if latest >= w:
            continue
        if inbox(cfg, f"Quota: Rolle {role} wurde um {hm(cfg, w)} geweckt, ihr Verlauf zeigt seitdem keine Reaktion. "
                      "Verdacht auf ein unerkanntes Limit oder eine hängende Sitzung; bitte pocket-status prüfen.\n"):
            told[role] = t_now
            log(f"{role}: keine Reaktion seit dem Wecken, Concierge informiert")


def refresh_card(cfg, st, t_now):
    if not cfg.card:
        return
    card = build_card(cfg, st, t_now)
    digest = hashlib.sha256(json.dumps(card, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    path = os.path.join(cfg.qdir, "card.sha256")
    try:
        old = open(path).read().strip()
    except OSError:
        old = ""
    if digest == old:
        return
    if send_card(cfg, card):
        write_atomic(path, digest + "\n")
        log("Quota-Karte aktualisiert")


# --- Befehle ------------------------------------------------------------------------

def cmd_scan(cfg, a):
    t = now()
    with locked(cfg):
        st = State(cfg)
        scan(cfg, st, t)
        if a.pane:
            if a.role not in cfg.roles:
                log(f"Rolle unbekannt: {a.role}")
                return 2
            scan_pane(cfg, st, t, a.role, sys.stdin.read()[-20000:], a.before)
        st.save()
    return 0


def cmd_count(cfg, a):
    print(sum(1 for ln in sys.stdin.read()[-20000:].splitlines() if cfg.pattern.search(ln)))
    return 0


def cmd_mode(cfg, a):
    print(mode(cfg, State(cfg), now()))
    return 0


def cmd_pending_resume(cfg, a):
    p = State(cfg).data.get("pause")
    return 0 if p and p.get("until", 0) <= now() and not p.get("resumed") else 1


def wake_plan(cfg, st, t_now, save_mode):
    it = interrupted(cfg, st)
    plan = []
    for role in cfg.roles:
        pend = pending(cfg, role)
        urgent = [j["start"] for j in pend if j["priority"] == "dringend"]
        if urgent:
            plan.append((0, min(urgent), role, "dringend"))
        elif save_mode:
            continue
        elif role in it or pend:
            ages = [j["start"] for j in pend] + ([it[role]] if role in it else [])
            plan.append((1, min(ages), role, "unterbrochen" if role in it else "normal"))
    plan.sort()
    return [(role, reason, 1 if role in it else 0) for _, _, role, reason in plan]


def release_parked(cfg, role):
    moved = 0
    base = inbox_dir(cfg, role)
    for path in glob.glob(os.path.join(base, "parked", "*.md")):
        if read_header(path).get("park_reason") == "quota":
            target = os.path.join(base, os.path.basename(path))
            if not os.path.exists(target):
                os.rename(path, target)
                moved += 1
    if moved:
        log(f"{role}: {moved} quota-geparkte Aufträge wieder in der Inbox")
    return moved


def cmd_wake_plan(cfg, a):
    t = now()
    with locked(cfg):
        st = State(cfg)
        if a.after_pause:
            for role in cfg.roles:
                release_parked(cfg, role)
            p = st.data.get("pause")
            if p and p.get("until", 0) <= t:
                p["resumed"] = True
            st.save()
        m = mode(cfg, st, t)
        if m == "paused":
            return 0
        for role, reason, intr in wake_plan(cfg, st, t, m == "save"):
            print(f"{role} {reason} {intr}")
    return 0


def cmd_is_interrupted(cfg, a):
    return 0 if a.role in interrupted(cfg, State(cfg)) else 1


def cmd_woke(cfg, a):
    t = now()
    with locked(cfg):
        st = State(cfg)
        st.data.setdefault("wakes", {})[a.role] = t
        if a.continued:
            st.data.setdefault("continued", {})[a.role] = t
        st.save()
    return 0


def cmd_ack_paused(cfg, a):
    """Während einer Pause: Aufträge vom Gerät (from: web) einmal mit einer Karte quittieren."""
    t = now()
    with locked(cfg):
        st = State(cfg)
        p = active_pause(st, t)
        if not p:
            return 0
        acked = st.data.setdefault("acked", [])
        changed = False
        for path in a.files:
            if read_header(path).get("from") != "web":
                continue
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    m = JOB_RE.search(f.read(4000))
            except OSError:
                continue
            if not m or m.group(1) in acked:
                continue
            text = f"Quota-Pause bis {show(cfg, p['until'])}. Dein Auftrag ist abgelegt und wird danach bearbeitet."
            try:
                r = subprocess.run([cfg.card_cmd, "--job", m.group(1), "--text", text], capture_output=True,
                                   text=True, timeout=30, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if r.returncode == 0:
                acked.append(m.group(1))
                changed = True
                log(f"Job {m.group(1)}: während der Pause quittiert")
        if changed:
            del acked[:-200]
            st.save()
    return 0


def parse_until(spec, t_now, cfg):
    spec = (spec or "").strip()
    if not spec:
        return None
    if re.fullmatch(r"\d{1,2}:\d{2}", spec):
        h, m = map(int, spec.split(":"))
        if h > 23 or m > 59:
            return None
        base = dt.datetime.fromtimestamp(t_now, cfg.tz)
        cand = base.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand.timestamp() <= t_now:
            cand += dt.timedelta(days=1)
        return cand.timestamp()
    try:
        r = subprocess.run(["date", "-d", spec, "+%s"], capture_output=True, text=True, timeout=5,
                           env={**os.environ, "TZ": cfg.tzname})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return float(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().lstrip("-").isdigit() else None


def cmd_pause(cfg, a):
    t = now()
    until = parse_until(a.until, t, cfg)
    if until is None:
        log(f"Zeitpunkt nicht lesbar: {a.until}")
        return 2
    if until <= t:
        log(f"Zeitpunkt liegt in der Vergangenheit: {show(cfg, until)}")
        return 2
    with locked(cfg):
        st = State(cfg)
        if not apply_pause(cfg, st, t, until, "manual", "concierge", "manual"):
            print(f"Pause gilt schon bis {show(cfg, st.data['pause']['until'])} (verkürzen nur mit resume)")
            return 0
        st.save()
    print(f"Quota-Pause bis {show(cfg, until)}")
    return 0


def cmd_resume(cfg, a):
    t = now()
    with locked(cfg):
        st = State(cfg)
        p = active_pause(st, t)
        if not p:
            print("Keine aktive Pause")
            return 0
        p["until"] = int(t)
        p["resumed"] = False
        st.save()
    print("Pause aufgehoben; der Watcher weckt jetzt geordnet")
    return 0


def fresh_state(cfg):
    """Zustand mit neu gelesenen Verläufen; als root nur lesen (der Zustand gehört dem Pocket-Benutzer)."""
    if os.geteuid() != 0:
        try:
            with locked(cfg):
                st = State(cfg)
                scan(cfg, st, now())
                st.save()
        except OSError:
            pass
    return State(cfg)


def cmd_status(cfg, a):
    st = fresh_state(cfg)
    lines, d = status_lines(cfg, st, now())
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    else:
        print("\n".join(lines if a.short else (lines if active_pause(st, now()) else ["Quota: keine Pause"] + lines)))
    return 0


def cmd_stats(cfg, a):
    if not 1 <= a.days <= 90:
        log("--days: 1 bis 90")
        return 2
    t = now()
    s = stats(cfg, t, a.days)
    if a.json:
        s["usage"] = usage_now(cfg, t)
        print(json.dumps(s, ensure_ascii=False, indent=1))
    else:
        print_stats(cfg, s, usage_now(cfg, t))
    return 0


def cmd_card(cfg, a):
    card = build_card(cfg, fresh_state(cfg), now())
    if a.send:
        if not send_card(cfg, card):
            log("Karte nicht angenommen (pocket-card)")
            return 1
        print("Quota-Karte geschickt")
        return 0
    print(json.dumps(card, ensure_ascii=False))
    return 0


def cmd_statusline(cfg, a):
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    t = now()
    rl = data.get("rate_limits") if isinstance(data.get("rate_limits"), dict) else {}
    snap = {"ts": int(t)}
    parts = []
    for k, label in (("five_hour", "5h"), ("seven_day", "Woche")):
        w = rl.get(k)
        if isinstance(w, dict) and isinstance(w.get("used_percentage"), (int, float)) \
                and isinstance(w.get("resets_at"), (int, float)):
            snap[k] = {"pct": float(w["used_percentage"]), "resets_at": int(w["resets_at"])}
            parts.append(f"{label} {w['used_percentage']:.0f} %")
    if len(snap) > 1:
        ws = data.get("workspace") if isinstance(data.get("workspace"), dict) else {}
        cwd = ws.get("current_dir") or data.get("cwd") or ""
        rel = os.path.relpath(cwd, os.path.join(cfg.home, "roles")) if isinstance(cwd, str) and cwd else ""
        role = rel.split(os.sep)[0] if rel and not rel.startswith("..") else "other"
        role = role if NAME_RE.match(role) else "other"
        try:
            write_atomic(os.path.join(cfg.qdir, f"rate-{role}.json"), json.dumps(snap) + "\n")
        except OSError:
            pass
    p = active_pause(State(cfg), t)
    line = "Quota " + " · ".join(parts) if parts else "Quota: noch keine Daten"
    if p:
        line += f" · Pause bis {hm(cfg, p['until'])}"
    print(line)
    return 0


def cmd_tick(cfg, a):
    t = now()
    with locked(cfg):
        st = State(cfg)
        scan(cfg, st, t)
        check_warnings(cfg, st, t)
        check_nightly(cfg, st, t)
        check_silent(cfg, st, t)
        refresh_card(cfg, st, t)
        st.save()
    return 0


def cmd_nightly_allowed(cfg, a):
    m = mode(cfg, State(cfg), now())
    if m == "paused":
        print("Quota-Pause: Nachtwartung entfällt heute")
        return 1
    if m == "save":
        print("Sparbetrieb: Nachtwartung entfällt heute")
        return 1
    return 0


def cmd_nightly_start(cfg, a):
    t = now()
    if not a.file:
        return 0
    with locked(cfg):
        st = State(cfg)
        wk = usage_now(cfg, t).get("seven_day")
        st.data["nightly"] = {"file": os.path.basename(a.file), "start": int(t),
                              "start_pct": wk["pct"] if wk else None, "stop_sent": False}
        st.save()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pocket-quota", description="Quota-Management (Spec 003)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")
    p.add_argument("--short", action="store_true")
    p = sub.add_parser("stats")
    p.add_argument("--json", action="store_true")
    p.add_argument("--days", type=int, default=7)
    p = sub.add_parser("card")
    p.add_argument("--send", action="store_true")
    p = sub.add_parser("pause")
    p.add_argument("until", nargs="?", default="")
    sub.add_parser("resume")
    p = sub.add_parser("scan")
    p.add_argument("--role", default="")
    p.add_argument("--pane", action="store_true")
    p.add_argument("--before", type=int, default=0)
    sub.add_parser("count-limit-lines")
    sub.add_parser("mode")
    sub.add_parser("pending-resume")
    p = sub.add_parser("wake-plan")
    p.add_argument("--after-pause", action="store_true")
    p = sub.add_parser("is-interrupted")
    p.add_argument("role")
    p = sub.add_parser("woke")
    p.add_argument("role")
    p.add_argument("--continued", action="store_true")
    p = sub.add_parser("ack-paused")
    p.add_argument("files", nargs="+")
    sub.add_parser("statusline")
    sub.add_parser("tick")
    sub.add_parser("nightly-allowed")
    p = sub.add_parser("nightly-start")
    p.add_argument("file", nargs="?", default="")
    a = ap.parse_args(argv)
    cfg = Config()
    handlers = {"status": cmd_status, "stats": cmd_stats, "card": cmd_card, "pause": cmd_pause, "resume": cmd_resume,
                "scan": cmd_scan, "count-limit-lines": cmd_count, "mode": cmd_mode,
                "pending-resume": cmd_pending_resume, "wake-plan": cmd_wake_plan, "is-interrupted": cmd_is_interrupted,
                "woke": cmd_woke, "ack-paused": cmd_ack_paused, "statusline": cmd_statusline, "tick": cmd_tick,
                "nightly-allowed": cmd_nightly_allowed, "nightly-start": cmd_nightly_start}
    if a.cmd == "statusline":
        try:
            return cmd_statusline(cfg, a)
        except Exception:  # die Statuszeile darf nie stören
            print("Quota")
            return 0
    if a.cmd in ("woke", "is-interrupted") and a.role not in cfg.roles:
        log(f"Rolle unbekannt: {a.role}")
        return 2
    return handlers[a.cmd](cfg, a)


if __name__ == "__main__":
    sys.exit(main())
