"""Tabellen für GitHub in ``broker.db`` (data-model.md). Keine Geheimniswerte: das PAT liegt nur in OpenBao."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS github_repos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, repo TEXT NOT NULL, state TEXT NOT NULL,
  profile TEXT NOT NULL DEFAULT 'arbeiten', default_rule TEXT NOT NULL DEFAULT 'freigabe',
  workflow_rule TEXT NOT NULL DEFAULT 'freigabe', origin TEXT, purpose TEXT, created REAL, decided REAL, actor TEXT);
CREATE INDEX IF NOT EXISTS github_repos_lookup ON github_repos (identity, repo, state);
CREATE TABLE IF NOT EXISTS github_context (
  identity TEXT PRIMARY KEY, purpose TEXT, repo TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS github_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, identity TEXT NOT NULL, repo TEXT, op TEXT NOT NULL, display TEXT,
  canonical TEXT NOT NULL, hash TEXT NOT NULL, purpose TEXT, state TEXT NOT NULL, created REAL, decided REAL,
  valid_until REAL, used REAL, actor TEXT, reason TEXT);
CREATE INDEX IF NOT EXISTS github_requests_lookup ON github_requests (identity, hash, state);
"""

REPO_STATES = ("angefragt", "bestätigt", "abgelehnt", "entfernt", "verfallen")
PROFILES = ("arbeiten", "nur-lesen")
DEFAULT_RULES = ("freigabe", "frei", "frei-nach-ci")
WORKFLOW_RULES = ("freigabe", "frei")


def init(store) -> None:
    with store.lock:
        store.db.executescript(SCHEMA)
