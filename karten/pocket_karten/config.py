"""Einstellungen aus der Umgebung (Spec 023, contracts/). Nichts davon steht im Repo."""
from __future__ import annotations

import os
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")          # Broker-Zugang, wie SECRET_NAME
SOURCE_RE = re.compile(r"dienst:[a-z0-9][a-z0-9-]{0,62}")   # nur Dienste, nie Rollen
EXAMPLE_TOKENS = {"", "change-me", "geheim", "bitte-aendern"}


def _list(value: str) -> list[str]:
    return [x for x in re.split(r"[\s,]+", value or "") if x]


@dataclass
class Config:
    data: Path
    role_socket: Path
    web_socket: Path
    server_dir: Path
    server_identity: str = "dienst:pocket-server"
    server_url: str = "http://127.0.0.1:8000"
    card_token: str = ""
    legacy_token: str = ""
    legacy_db: Path | None = None
    frame_push: list[str] = field(default_factory=list)
    frame_path: str = "/api/push/v1/frames/{frame_id}/image?dither=none"
    picpak_mode: str = "schatten"          # schatten | upload
    tz: str = "Europe/Berlin"
    online_s: float = 120.0
    request_deadline_s: float = 90.0
    refresh_rules: dict[str, str] = field(default_factory=lambda: {"heute": "heute-{T}"})
    secret_cmd: list[str] = field(default_factory=lambda: ["pocket-secret"])
    inbox_cmd: list[str] = field(default_factory=lambda: ["pocket-inbox"])
    remind_cmd: list[str] = field(default_factory=lambda: ["pocket-remind"])
    web_peer: str = ""                     # mit H1: nur diese Identität am Web-Socket
    # Spec 040: mit Härtung H1 (POCKET_CONCIERGE_HARDENING=1) von außen nur ansehen und Rechte mindern
    hardening: bool = False
    # Spec 025: Quellen, die eine Karte an genau ein Gerät richten dürfen (an_geraet)
    target_sources: tuple[str, ...] = ("dienst:pocket-eingang", "dienst:pocket-server")
    # Spec 025: Antworten auf Karten dieser Quellen gehen an deren Rollen-Socket statt an den Concierge
    answer_targets: dict[str, str] = field(
        default_factory=lambda: {"dienst:pocket-eingang": "/run/pocket-eingang/rolle.sock"})

    @classmethod
    def from_env(cls, env=None) -> "Config":
        env = os.environ if env is None else env
        home = Path(env.get("HOME") or Path.home())
        data = Path(os.path.expanduser(env.get("PKK_DATA") or str(home / ".local/share/pocket-concierge/karten")))
        run = Path(env.get("PKK_RUN_DIR") or "/run/pocket-karten")
        legacy_data = env.get("PDC_DATA") or str(home / ".local/share/pocket-concierge/server")
        legacy_db = Path(os.path.expanduser(env.get("PKK_LEGACY_DB") or str(Path(legacy_data) / "pdc.db")))
        token = (env.get("PDC_TOKEN") or "").strip()
        rules = {}
        for item in _list(env.get("PKK_AUFFRISCHEN", "heute=heute-{T}")):
            typ, _, pattern = item.partition("=")
            if typ and pattern:
                rules[typ] = pattern
        mode = (env.get("POCKET_CONCIERGE_KARTEN_PICPAK") or "schatten").strip()
        targets = {}
        for item in _list(env.get("PKK_ANTWORT_ZIELE", "dienst:pocket-eingang=/run/pocket-eingang/rolle.sock")):
            source, _, path = item.partition("=")
            if SOURCE_RE.fullmatch(source) and path.startswith("/"):
                targets[source] = path
        return cls(
            data=data,
            role_socket=Path(env.get("PKK_ROLE_SOCKET") or str(run / "rolle.sock")),
            web_socket=Path(env.get("PKK_WEB_SOCKET") or str(run / "web.sock")),
            server_dir=Path(env.get("PKK_SERVER_DIR") or str(REPO / "server")),
            server_identity=env.get("PKK_SERVER_IDENTITY") or "dienst:pocket-server",
            server_url=env.get("PKK_SERVER_URL") or f"http://127.0.0.1:{env.get('PDC_PORT') or 8000}",
            card_token=(env.get("PDC_CARD_TOKEN") or "").strip(),
            legacy_token="" if token in EXAMPLE_TOKENS else token,
            legacy_db=legacy_db,
            frame_push=[e.partition(":")[0] for e in _list(env.get("POCKET_CONCIERGE_FRAME_PUSH", ""))
                        if NAME_RE.fullmatch(e.partition(":")[0])],
            frame_path=(env.get("POCKET_CONCIERGE_FRAME_PUSH_PATH") or cls.frame_path).strip(),
            picpak_mode=mode if mode in ("schatten", "upload") else "schatten",
            tz=(env.get("POCKET_CONCIERGE_TZ") or "Europe/Berlin").strip(),
            online_s=float(env.get("PKK_ONLINE_S") or 120),
            request_deadline_s=float(env.get("PKK_ANFORDERN_FRIST_S") or 90),
            refresh_rules=rules,
            secret_cmd=shlex.split(env.get("PKK_SECRET_CMD") or "pocket-secret"),
            inbox_cmd=shlex.split(env.get("PKK_INBOX_CMD") or "pocket-inbox"),
            remind_cmd=shlex.split(env.get("PKK_REMIND_CMD") or "pocket-remind"),
            web_peer=env.get("PKK_WEB_PEER") or "",
            hardening=(env.get("POCKET_CONCIERGE_HARDENING") or "0").strip() == "1",
            target_sources=tuple(x for x in _list(env.get("PKK_ZIEL_QUELLEN",
                                                         "dienst:pocket-eingang dienst:pocket-server"))
                                 if SOURCE_RE.fullmatch(x)),
            answer_targets=targets,
        )


def server_modules(cfg: Config):
    """cards.py und picpak.py aus server/ (eine Quelle für Prüfung und Renderer, Paritätstests bleiben)."""
    path = str(cfg.server_dir)
    if path not in sys.path:
        sys.path.insert(0, path)
    import cards  # noqa: PLC0415
    return cards
