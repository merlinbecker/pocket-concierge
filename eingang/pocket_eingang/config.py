"""Einstellungen aus der Umgebung (Spec 024, contracts/). Nichts davon steht im Repo."""
from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,30}")
DEFAULT_MODEL = "claude-haiku-5-5"


def _list(value: str) -> list[str]:
    return [x for x in re.split(r"[\s,]+", value or "") if x]


def _num(env, name: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(env.get(name) or default)
    except ValueError:
        return default
    return v if lo <= v <= hi else default


@dataclass
class Config:
    data: Path
    role_socket: Path
    web_socket: Path
    usage_file: Path
    triage_dir: Path
    audio_root: Path | None = None
    roles: list[str] = field(default_factory=lambda: ["concierge"])
    projects: list[str] = field(default_factory=list)
    server_identity: str = "dienst:pocket-server"
    karten_identity: str = "dienst:pocket-karten"      # Spec 025: Antworten auf Quittungskarten
    concierge: str = "rolle:concierge"
    concierge_role: str = "concierge"
    triage: bool = True
    triage_model: str = DEFAULT_MODEL
    triage_cmd: list[str] = field(default_factory=list)      # leer = Standardaufruf (triage.py)
    triage_timeout: float = 60.0
    triage_modes: tuple[str, ...] = ("normal", "save")
    card_cmd: list[str] = field(default_factory=lambda: ["pocket-card"])
    inbox_cmd: list[str] = field(default_factory=lambda: ["pocket-inbox"])
    quota_cmd: list[str] = field(default_factory=lambda: ["pocket-quota"])
    batch_max: int = 10
    collect_s: float = 60.0
    collect_max_s: float = 300.0
    remind_s: float = 3600.0
    max_work_s: float = 4 * 3600.0
    max_attempts: int = 3
    keep_days: float = 90.0
    ui_public_write: bool = True
    web_peer: str = ""
    tz: str = "Europe/Berlin"

    @classmethod
    def from_env(cls, env=None) -> "Config":
        env = os.environ if env is None else env
        home = Path(env.get("HOME") or Path.home())
        data = Path(os.path.expanduser(env.get("PQE_DATA") or str(home / ".local/share/pocket-concierge/eingang")))
        run = Path(env.get("PQE_RUN_DIR") or "/run/pocket-eingang")
        state = home / ".local/state/pocket-concierge"
        roles = [r for r in _list(env.get("POCKET_CONCIERGE_ROLES", "")) if NAME_RE.fullmatch(r)] or ["concierge"]
        audio = env.get("PQE_AUDIO_ROOT") or ""
        modes = tuple(m for m in _list(env.get("PQE_TRIAGE_MODI", "normal,save")) if m in ("normal", "save"))
        concierge_role = env.get("PQE_CONCIERGE_ROLE") or "concierge"
        return cls(
            data=data,
            role_socket=Path(env.get("PQE_ROLE_SOCKET") or str(run / "rolle.sock")),
            web_socket=Path(env.get("PQE_WEB_SOCKET") or str(run / "web.sock")),
            usage_file=Path(os.path.expanduser(env.get("PQE_USAGE_FILE") or str(state / "eingang-triage.jsonl"))),
            triage_dir=Path(os.path.expanduser(env.get("PQE_TRIAGE_DIR") or str(state / "eingang-triage"))),
            audio_root=Path(os.path.expanduser(audio)) if audio else None,
            roles=roles,
            projects=[p for p in _list(env.get("PQE_PROJEKTE", ""))][:30],
            server_identity=env.get("PQE_SERVER_IDENTITY") or "dienst:pocket-server",
            karten_identity=env.get("PQE_KARTEN_IDENTITY") or "dienst:pocket-karten",
            concierge=f"rolle:{concierge_role}",
            concierge_role=concierge_role,
            triage=(env.get("PQE_TRIAGE") or "an") != "aus",
            triage_model=env.get("PQE_TRIAGE_MODEL") or DEFAULT_MODEL,
            triage_cmd=shlex.split(env.get("PQE_TRIAGE_CMD") or ""),
            triage_timeout=_num(env, "PQE_TRIAGE_TIMEOUT_S", 60, 5, 600),
            triage_modes=modes or ("normal",),
            card_cmd=shlex.split(env.get("PQE_CARD_CMD") or "pocket-card"),
            inbox_cmd=shlex.split(env.get("PQE_INBOX_CMD") or "pocket-inbox"),
            quota_cmd=shlex.split(env.get("PQE_QUOTA_CMD") or "pocket-quota"),
            batch_max=int(_num(env, "PQE_BATCH_MAX", 10, 1, 50)),
            collect_s=_num(env, "PQE_SAMMEL_S", 60, 0, 3600),
            collect_max_s=_num(env, "PQE_SAMMEL_MAX_S", 300, 0, 7200),
            remind_s=_num(env, "PQE_ERINNERN_S", 3600, 300, 86400),
            max_work_s=_num(env, "PQE_MAX_BEARBEITUNG_S", 4 * 3600, 300, 7 * 86400),
            max_attempts=int(_num(env, "PQE_MAX_VERSUCHE", 3, 1, 20)),
            keep_days=_num(env, "PQE_AUFBEWAHRUNG_TAGE", 90, 1, 3650),
            ui_public_write=(env.get("PQE_UI_PUBLIC_WRITE") or "1") != "0",
            web_peer=env.get("PQE_WEB_PEER") or "",
            tz=(env.get("POCKET_CONCIERGE_TZ") or "Europe/Berlin").strip(),
        )
