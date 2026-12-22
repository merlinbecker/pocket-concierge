"""Generator der Frontdoor (host/lib/frontdoor.py, Spec 011): Seiten prüfen, Konfiguration erzeugen."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parent.parent / "lib"
sys.path.insert(0, str(LIB))

import frontdoor as fd  # noqa: E402

PORTS = {8000, 8001, 8080, 8081}


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    (h / "rolle" / "app" / "dist").mkdir(parents=True)
    (h / "rolle" / "app" / "dist" / "index.html").write_text("<h1>x</h1>")
    return h


def site(tmp_path, name, body, fn=None):
    d = tmp_path / "sites"
    d.mkdir(exist_ok=True)
    (d / f"{fn or name}.conf").write_text(body)
    return d


def static(name, target, extra=""):
    return f"NAME={name}\nTITLE=Titel\nTYPE=static\nTARGET={target}\n{extra}"


def render_args(tmp_path, home, sites_dir, *extra):
    return ["render", "--sites-dir", str(sites_dir), "--root", str(home), "--out-dir", str(tmp_path / "out"),
            "--runtime-dir", str(tmp_path / "rt"), "--access-log", "off", *extra]


def conf_of(tmp_path):
    return (tmp_path / "out" / "nginx.conf").read_text()


def blocks(conf):
    """(Tailnet-Block, öffentlicher Block)."""
    i = conf.index("# Zone public")
    return conf[conf.index("# Zone tailnet"):i], conf[i:]


# ---------- Namen ----------

@pytest.mark.parametrize("name", ["app", "a", "mein-projekt", "x1", "a" * 32])
def test_valid_names(name):
    assert fd.check_name(name) == name


@pytest.mark.parametrize("name", ["", "App", "-app", "app-", "a.b", "a/b", "..", "a_b", "a b", "a" * 33,
                                  "concierge", "login", "auth", "api", "web", "internal", "health", "inbox",
                                  "events", "rec", "task-text", "assets"])
def test_invalid_or_reserved_names(name):
    with pytest.raises(fd.SiteError):
        fd.check_name(name)


# ---------- statische Ziele ----------

def test_static_ok_and_resolved(home):
    assert fd.check_static(str(home / "rolle/app/dist"), str(home)) == str((home / "rolle/app/dist").resolve())


@pytest.mark.parametrize("target", ["relativ/pfad", "/etc", "/", "{home}", "{home}/../x", "{home}/fehlt",
                                    "{home}/rolle/app/dist/index.html", "{home}/rolle/app/dist;evil",
                                    "{home}/rolle/app/dist\n", "{home}/rolle/app dist"])
def test_static_rejected(home, target):
    with pytest.raises(fd.SiteError):
        fd.check_static(target.format(home=home), str(home))


def test_static_dot_folder_rejected(home):
    hidden = home / ".claude" / "dist"
    hidden.mkdir(parents=True)
    with pytest.raises(fd.SiteError, match="versteckt"):
        fd.check_static(str(hidden), str(home))
    git = home / "rolle" / "app" / ".git"
    git.mkdir()
    with pytest.raises(fd.SiteError):
        fd.check_static(str(git), str(home))


def test_static_symlink_outside_rejected(home, tmp_path):
    outside = tmp_path / "draussen"
    outside.mkdir()
    (home / "link").symlink_to(outside)
    with pytest.raises(fd.SiteError, match="unterhalb"):
        fd.check_static(str(home / "link"), str(home))
    (home / "innen").symlink_to(home / "rolle" / "app" / "dist")   # Symlink nach innen: aufgelöst erlaubt
    assert fd.check_static(str(home / "innen"), str(home)).endswith("rolle/app/dist")


def test_root_prefix_is_not_enough(tmp_path):
    root = tmp_path / "home"
    root.mkdir()
    sibling = tmp_path / "home2" / "dist"
    sibling.mkdir(parents=True)
    with pytest.raises(fd.SiteError):
        fd.check_static(str(sibling), str(root))


# ---------- Dienste ----------

@pytest.mark.parametrize("target,out", [("http://127.0.0.1:5173", "127.0.0.1:5173"),
                                        ("http://127.0.0.1:5173/", "127.0.0.1:5173"),
                                        ("http://[::1]:9000", "[::1]:9000")])
def test_upstream_ok(target, out):
    assert fd.check_upstream(target, PORTS) == out


@pytest.mark.parametrize("target", ["http://example.org:80", "http://10.0.0.1:5000", "https://127.0.0.1:5000",
                                    "http://localhost:5000", "http://127.0.0.1:80", "http://127.0.0.1:99999",
                                    "http://127.0.0.1:8000", "http://127.0.0.1:8081", "http://127.0.0.1:5000/pfad",
                                    "http://127.0.0.1:5000;", "127.0.0.1:5000"])
def test_upstream_rejected(target):
    with pytest.raises(fd.SiteError):
        fd.check_upstream(target, PORTS)


# ---------- Dateien ----------

def test_file_parsing_and_errors(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist", "ZONE='tailnet-only'\nSPA=0\n# Kommentar\n"))
    site(tmp_path, "falsch", static("anders", home / "rolle/app/dist"))            # Name ≠ Dateiname
    site(tmp_path, "zone", static("zone", home / "rolle/app/dist", "ZONE=intern\n"))
    site(tmp_path, "unbekannt", static("unbekannt", home / "rolle/app/dist", "ROOT=/\n"))
    site(tmp_path, "doppelt", static("doppelt", home / "rolle/app/dist", "TYPE=static\n"))
    site(tmp_path, "typ", "NAME=typ\nTYPE=php\nTARGET=/x\n")
    site(tmp_path, "concierge", static("concierge", home / "rolle/app/dist"))
    (d / "notiz.txt").write_text("egal")
    sites, errors = fd.load_sites(str(d), str(home), PORTS)
    assert [s.name for s in sites] == ["app"]
    assert sites[0].zone == "tailnet-only" and sites[0].spa is False
    assert sorted(e[0] for e in errors) == ["concierge.conf", "doppelt.conf", "falsch.conf", "typ.conf",
                                             "unbekannt.conf", "zone.conf"]


def test_title_cleaned(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist").replace("TITLE=Titel", "TITLE=A\x07B" + "x" * 80))
    sites, errors = fd.load_sites(str(d), str(home), PORTS)
    assert errors   # Steuerzeichen in der Datei sind ein Fehler
    assert fd.clean_title("A\x07B", "app") == "AB" and fd.clean_title("", "app") == "app"
    assert len(fd.clean_title("x" * 80, "app")) == 60


# ---------- Erzeugen ----------

def test_render_zones_and_locations(tmp_path, home):
    dist = home / "rolle/app/dist"
    site(tmp_path, "app", static("app", dist))
    site(tmp_path, "intern", "NAME=intern\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\nZONE=tailnet-only\n")
    d = site(tmp_path, "kaputt", "NAME=kaputt\nTYPE=static\nTARGET=/etc\n")
    assert fd.main(render_args(tmp_path, home, d)) == 0
    conf = conf_of(tmp_path)
    tailnet, public = blocks(conf)
    assert "listen 127.0.0.1:8080;" in tailnet and "listen 127.0.0.1:8081;" in public
    assert "http://127.0.0.1:8000/auth/check" in tailnet and "http://127.0.0.1:8001/auth/check" in public
    assert "127.0.0.1:8000" not in public and "127.0.0.1:8001" not in tailnet
    assert "location /app/" in tailnet and "location /app/" in public
    assert "location /intern/" in tailnet and "/intern/" not in public
    assert "kaputt" not in conf and "/etc/" not in conf.replace("/etc/nginx/mime.types", "")
    assert f"alias {dist.resolve()}/;" in conf
    assert "add_header Strict-Transport-Security" in public and "add_header Strict-Transport-Security" not in tailnet
    assert 'proxy_set_header Tailscale-User-Login "";' in public and "Tailscale-User-Login" not in tailnet
    assert "proxy_set_header X-PDC-Zone public;" in public and "proxy_set_header X-PDC-Zone tailnet;" in tailnet
    for path in ("location ^~ /internal/", "location = /health", "location = /auth/check", "location ~ /\\."):
        assert path in tailnet and path in public
    assert "task-text" in public and "task-text" not in tailnet     # Geräte-API nur im Tailnet
    assert tailnet.count("auth_request /_pdc_auth;") == 3            # /concierge/, /app/, /intern/
    data = json.loads((tmp_path / "out" / "sites.json").read_text())
    assert data == {"sites": [{"name": "app", "title": "Titel", "type": "static", "zone": "public"},
                              {"name": "intern", "title": "intern", "type": "upstream", "zone": "tailnet-only"}]}


def test_render_static_options(tmp_path, home):
    site(tmp_path, "spa", static("spa", home / "rolle/app/dist"))
    d = site(tmp_path, "ohne", static("ohne", home / "rolle/app/dist", "SPA=0\n"))
    fd.main(render_args(tmp_path, home, d))
    tailnet, _ = blocks(conf_of(tmp_path))
    assert "try_files $uri $uri/ /spa/index.html;" in tailnet
    assert "location = /ohne/ {" in tailnet and "try_files $uri $uri/index.html =404;" in tailnet
    assert "disable_symlinks on from=$document_root;" in tailnet and "autoindex off;" in tailnet
    assert "limit_except GET { deny all; }" in tailnet
    assert "add_header Cache-Control $pdc_static_cache always;" in tailnet
    assert "open_file_cache" not in tailnet   # Neu-Build gilt sofort


def test_render_upstream_options(tmp_path, home):
    site(tmp_path, "a", "NAME=a\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\n")
    d = site(tmp_path, "b", "NAME=b\nTYPE=upstream\nTARGET=http://[::1]:5174\nSTRIP=1\n")
    fd.main(render_args(tmp_path, home, d))
    conf = conf_of(tmp_path)
    assert "proxy_pass http://127.0.0.1:5173;" in conf and "proxy_pass http://[::1]:5174/;" in conf
    assert "proxy_set_header Cookie $pdc_cookie;" in conf and "proxy_buffering off;" in conf
    assert "proxy_set_header Upgrade $http_upgrade;" in conf
    assert "__Host-pdc-[a-z]+=" in conf


def test_render_without_sites_dir(tmp_path, home):
    assert fd.main(render_args(tmp_path, home, tmp_path / "fehlt")) == 0
    assert "location /concierge/" in conf_of(tmp_path)
    assert json.loads((tmp_path / "out" / "sites.json").read_text()) == {"sites": []}


def test_log_format_without_secrets(tmp_path, home):
    fd.main(render_args(tmp_path, home, tmp_path / "fehlt"))
    line = next(ln for ln in conf_of(tmp_path).splitlines() if "log_format" in ln)
    for bad in ("$request_uri", "$http_cookie", "$args", "$remote_addr", "$http_"):
        assert bad not in line


def test_write_and_validate(tmp_path, home):
    d = tmp_path / "sites"
    base = ["--sites-dir", str(d), "--root", str(home)]
    assert fd.main(["write", *base, "--name", "app", "--type", "static",
                    "--target", str(home / "rolle/app/dist"), "--title", "Meine App", "--spa", "0"]) == 0
    text = (d / "app.conf").read_text()
    assert "NAME=app" in text and "SPA=0" in text and "STRIP" not in text
    assert oct((d / "app.conf").stat().st_mode & 0o777) == "0o644"
    assert fd.main(["write", *base, "--name", "app", "--type", "static",
                    "--target", str(home / "rolle/app/dist")]) == 3
    assert fd.main(["write", *base, "--name", "app", "--type", "static", "--replace",
                    "--target", str(home / "rolle/app/dist")]) == 0
    assert fd.main(["write", *base, "--name", "concierge", "--type", "static",
                    "--target", str(home / "rolle/app/dist")]) == 2
    assert fd.main(["write", *base, "--name", "x", "--type", "upstream", "--target", "http://10.0.0.1:80"]) == 2
    assert not (d / "concierge.conf").exists() and not (d / "x.conf").exists()
    assert fd.main(["validate", *base]) == 0
    (d / "kaputt.conf").write_text("NAME=kaputt\n")
    assert fd.main(["validate", *base]) == 1
    assert fd.main(["validate", *base, "--name", "app"]) == 0


@pytest.mark.skipif(not (os.environ.get("FRONTDOOR_NGINX") or shutil.which("nginx")), reason="nginx fehlt")
def test_nginx_accepts_config(tmp_path, home):
    nginx = os.environ.get("FRONTDOOR_NGINX") or shutil.which("nginx")
    mime = os.environ.get("MIME_TYPES", "/etc/nginx/mime.types")
    site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    site(tmp_path, "ohne", static("ohne", home / "rolle/app/dist", "SPA=0\n"))
    d = site(tmp_path, "dienst", "NAME=dienst\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\nSTRIP=1\n")
    (tmp_path / "rt").mkdir()
    assert fd.main(render_args(tmp_path, home, d, "--mime-types", mime,
                               "--broker-socket", "/run/pocket-broker/web.sock",
                               "--karten-socket", "/run/pocket-karten/web.sock",
                               "--eingang-socket", "/run/pocket-eingang/web.sock", "--files-max-mb", "200")) == 0
    env = {k: v for k, v in os.environ.items() if k != "NGINX"}
    r = subprocess.run([nginx, "-e", "stderr", "-t", "-c", str(tmp_path / "out" / "nginx.conf")],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr


# ---------- Kartenverteiler (Spec 023) ----------

def test_karten_owner_only_und_geraete_zone(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--karten-socket", "/run/pocket-karten/web.sock")) == 0
    tail, pub = blocks(conf_of(tmp_path))
    for blk, zone in ((tail, "tailnet"), (pub, "public")):
        k = blk[blk.index("location /karten/ {"):]
        k = k[:k.index("}")]
        assert "set $pdc_site_zone owner-only;" in k and "auth_request /_pdc_auth;" in k
        assert "proxy_pass http://unix:/run/pocket-karten/web.sock;" in k
        assert f"proxy_set_header X-PDC-Zone {zone};" in k
    assert "geraet" in pub[pub.index("location ~ ^/(rec"):].split("\n")[0]
    sites = json.loads((tmp_path / "out" / "sites.json").read_text())["sites"]
    assert {"name": "karten", "title": "Kartenverteiler", "type": "karten", "zone": "owner-only"} in sites


def test_karten_aus_ist_404(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "location ~ ^/karten(/|$) {" in tail and "location ~ ^/karten(/|$) {" in pub
    assert fd.main(render_args(tmp_path, home, d, "--karten-socket", "/run/x;y")) == 1


# ---------- Eingangs-Queue (Spec 024) ----------

def test_eingang_zone_public(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--eingang-socket", "/run/pocket-eingang/web.sock")) == 0
    tail, pub = blocks(conf_of(tmp_path))
    for blk, zone in ((tail, "tailnet"), (pub, "public")):
        k = blk[blk.index("location /eingang/ {"):]
        k = k[:k.index("}")]
        assert "set $pdc_site eingang;" in k and "auth_request /_pdc_auth;" in k
        assert "owner-only" not in k
        assert "proxy_pass http://unix:/run/pocket-eingang/web.sock;" in k
        assert f"proxy_set_header X-PDC-Zone {zone};" in k
    sites = json.loads((tmp_path / "out" / "sites.json").read_text())["sites"]
    assert {"name": "eingang", "title": "Eingang", "type": "eingang", "zone": "public"} in sites
    assert "eingang" in fd.RESERVED


def test_eingang_aus_ist_404(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "location ~ ^/eingang(/|$) {" in tail and "location ~ ^/eingang(/|$) {" in pub
    assert fd.main(render_args(tmp_path, home, d, "--eingang-socket", "/run/x;y")) == 1


# ---------- Rechte-Broker (Spec 005) ----------

def test_broker_public_owner_only(tmp_path, home):
    """Spec 018: /broker/ auch öffentlich, nur Eigentümer (X-PDC-Site-Zone); Spec 034: kein Rückruf an den Broker."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--broker-socket", "/run/pocket-broker/web.sock")) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "location /broker/ {" in tail and "proxy_pass http://unix:/run/pocket-broker/web.sock;" in tail
    assert "client_body_buffer_size 1m;" in tail and "auth_request /_pdc_auth;" in tail
    assert "location /broker/ {" in pub and "location ~ ^/broker(/|$) {" not in pub
    b = pub[pub.index("location /broker/ {"):]
    b = b[:b.index("}")]
    assert "set $pdc_site_zone owner-only;" in b and "auth_request /_pdc_auth;" in b
    assert "proxy_set_header X-PDC-Zone public;" in b and 'proxy_set_header Tailscale-User-Login "";' in b
    # Spec 034: /auth/github/callback gehört allein pocket-server (location /), keine Weiche mehr zum Broker
    assert "_pdc_broker_stepup" not in pub and "stepup" not in pub and "$arg_state" not in pub
    assert "location = /auth/github/callback/broker {\n        return 404;" in pub
    assert "_pdc_broker_stepup" not in tail and "location = /auth/github/callback {" not in tail
    for block in (tail, pub):
        assert "proxy_set_header X-PDC-Site-Zone $pdc_site_zone;" in block and 'set $pdc_site_zone "";' in block
    sites = json.loads((tmp_path / "out" / "sites.json").read_text())["sites"]
    assert sites[0] == {"name": "broker", "title": "Rechte-Broker", "type": "broker", "zone": "owner-only"}


def test_broker_public_switch_off(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--broker-socket", "/run/pocket-broker/web.sock",
                               "--broker-public", "0")) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "location /broker/ {" in tail
    assert "unix:" not in pub and "location ~ ^/broker(/|$) {" in pub
    assert "location = /auth/github/callback/broker {\n        return 404;" in pub
    assert "_pdc_broker_stepup" not in pub and "location = /auth/github/callback {" not in pub
    sites = json.loads((tmp_path / "out" / "sites.json").read_text())["sites"]
    assert sites[0]["zone"] == "tailnet-only"


def test_site_zones(tmp_path, home):
    """Spec 018: owner-only öffentlich mit $pdc_site_zone, tailnet-only öffentlich gar nicht."""
    dist = home / "rolle/app/dist"
    site(tmp_path, "privat", static("privat", dist, "ZONE=owner-only\nSPA=0\n"))
    site(tmp_path, "offen", static("offen", dist))
    d = site(tmp_path, "intern", "NAME=intern\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\nZONE=tailnet-only\n")
    assert fd.main(render_args(tmp_path, home, d)) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "location /privat/ {" in pub and pub.count("set $pdc_site_zone owner-only;") == 2
    assert "location /offen/ {" in pub and "/intern/" not in pub and "location /intern/" in tail
    priv = pub[pub.index("location /privat/ {"):]
    priv = priv[:priv.index("}")]
    assert priv.index("alias ") < priv.index("try_files") and "set $pdc_site privat;" in priv
    sites = {s["name"]: s["zone"] for s in json.loads((tmp_path / "out" / "sites.json").read_text())["sites"]}
    assert sites == {"intern": "tailnet-only", "offen": "public", "privat": "owner-only"}
    with pytest.raises(fd.SiteError):
        fd.make_site({"NAME": "x", "TYPE": "static", "TARGET": str(dist), "ZONE": "intern"}, str(home), PORTS)


def test_zone_command(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist", "ZONE=tailnet-only\n"))
    base = ["--sites-dir", str(d), "--root", str(home)]
    assert fd.main(["zone", *base, "--name", "app", "--zone", "public"]) == 0
    text = (d / "app.conf").read_text()
    assert "ZONE=public" in text and f"TARGET={home / 'rolle/app/dist'}" in text and "TITLE=Titel" in text
    assert fd.main(["zone", *base, "--name", "app", "--zone", "intern"]) == 2
    assert fd.main(["zone", *base, "--name", "fehlt", "--zone", "public"]) == 2
    assert "ZONE=public" in (d / "app.conf").read_text()


def test_broker_off(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    tail, pub = blocks(conf_of(tmp_path))
    assert "/broker/" not in tail and "location ~ ^/broker(/|$) {" in pub
    assert all(s["name"] != "broker" for s in json.loads((tmp_path / "out" / "sites.json").read_text())["sites"])


def test_broker_name_reserved_and_socket_checked(tmp_path, home):
    with pytest.raises(fd.SiteError):
        fd.check_name("broker")
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--broker-socket", "/run/x;y")) == 1


# ---------- Gemeinsamer Eingang (Spec 015, Teil B) ----------

def test_separate_is_default_without_mark(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    conf = conf_of(tmp_path)
    assert fd.SHARED_MARK not in conf and "pdc_entry_zone" not in conf
    assert "location = /auth/emergency" in blocks(conf)[1] and "/auth/emergency" not in blocks(conf)[0]


def test_shared_entry(tmp_path, home):
    site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    d = site(tmp_path, "intern", "NAME=intern\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\nZONE=tailnet-only\n")
    assert fd.main(render_args(tmp_path, home, d, "--entrance", "shared", "--broker-socket", "/run/b/web.sock")) == 0
    conf = conf_of(tmp_path)
    assert conf.splitlines()[0] == fd.SHARED_MARK
    rt = tmp_path / "rt"
    entry = conf[conf.index("# Gemeinsamer Eingang"):conf.index("# Zone tailnet")]
    tailnet, public = blocks(conf)
    assert "listen 127.0.0.1:8080;" in entry and "8081" not in conf          # kein öffentlicher TCP-Port mehr
    assert f"listen unix:{rt}/tailnet.sock;" in tailnet and f"listen unix:{rt}/public.sock;" in public
    assert '"~^\\|.+" tailnet;' in entry and "default public;" in entry       # fail-safe öffentlich
    assert "underscores_in_headers off;" in entry and "ignore_invalid_headers on;" in entry
    assert 'map $pdc_entry_zone $pdc_entry_login { tailnet $http_tailscale_user_login; default ""; }' in entry
    assert "proxy_set_header Tailscale-User-Login $pdc_entry_login;" in entry
    assert 'proxy_set_header X-PDC-Zone "";' in entry
    # Zonen-Blöcke unverändert: Sperren der öffentlichen Zone, Broker und tailnet-only nur im Tailnet
    assert "task-text" in public and "location = /auth/emergency" in public
    assert "location /broker/" in public and "_pdc_broker_stepup" not in public   # Spec 018, 034
    assert "/intern/" not in public and "location /intern/" in tailnet and "location /broker/" in tailnet
    assert "proxy_set_header X-PDC-Zone public;" in public


@pytest.mark.parametrize("devices", ["0", "1"])   # 1: Geräte und Kopplung von außen (Spec 028 B, 037)
def test_shared_nginx_accepts_config(tmp_path, home, devices):
    import tempfile
    nginx = os.environ.get("FRONTDOOR_NGINX") or shutil.which("nginx")
    if not nginx:
        pytest.skip("nginx fehlt")
    mime = os.environ.get("MIME_TYPES", "/etc/nginx/mime.types")
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    rt = tempfile.mkdtemp(prefix="fd-")   # kurzer Pfad für Unix-Sockets
    args = render_args(tmp_path, home, d, "--mime-types", mime, "--entrance", "shared", "--devices-public", devices,
                       "--files-max-mb", "200")
    args[args.index("--runtime-dir") + 1] = rt
    assert fd.main(args) == 0
    env = {k: v for k, v in os.environ.items() if k != "NGINX"}
    r = subprocess.run([nginx, "-e", "stderr", "-t", "-c", str(tmp_path / "out" / "nginx.conf")],
                       capture_output=True, text=True, env=env)
    shutil.rmtree(rt, ignore_errors=True)
    assert r.returncode == 0, r.stderr


# ---------- Seitenname für die Seitenrechte (Spec 017) ----------

def test_site_name_passed_to_auth_check(tmp_path, home):
    dist = home / "rolle/app/dist"
    site(tmp_path, "app", static("app", dist, "SPA=0\n"))
    d = site(tmp_path, "dienst", "NAME=dienst\nTYPE=upstream\nTARGET=http://127.0.0.1:5173\n")
    assert fd.main(render_args(tmp_path, home, d, "--broker-socket", "/run/pocket-broker/web.sock")) == 0
    tailnet, public = blocks(conf_of(tmp_path))
    for block in (tailnet, public):
        assert 'set $pdc_site "";' in block
        assert "proxy_set_header X-PDC-Site $pdc_site;" in block
        assert block.count("set $pdc_site app;") == 2          # location = /app/ und location /app/
        assert "set $pdc_site dienst;" in block and "set $pdc_site concierge;" in block
    assert "set $pdc_site broker;" in tailnet and "set $pdc_site broker;" in public   # Spec 018


def test_devices_public_default_off(tmp_path, home):
    """Spec 028 B: ohne Schalter bleiben R1-Seite und Geräte-API öffentlich 404."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    conf = conf_of(tmp_path)
    tail, pub = blocks(conf)
    assert "location ~ ^/(rec|task-text|interaction|inbox|events|assets|geraet|r1)(/|$) {\n        return 404;" in pub
    assert "limit_req" not in conf
    with pytest.raises(fd.SiteError):
        fd.make_site({"NAME": "r1", "TYPE": "static", "TARGET": str(home / "rolle/app/dist")}, str(home), PORTS)


def test_devices_public_switch_on(tmp_path, home):
    """Spec 028 B (ADR 66): nur /r1/ und die Geräte-API an pocket-server, Kopplung und Assets weiter 404."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--devices-public", "1")) == 0
    conf = conf_of(tmp_path)
    tail, pub = blocks(conf)
    assert "limit_req_zone $binary_remote_addr zone=pdc_geraete:1m rate=20r/s;" in conf
    loc = pub[pub.index("location ~ ^/(r1|task-text|interaction|inbox|events)(/|$) {"):]
    loc = loc[:loc.index("\n    }")]
    rec = pub[pub.index("location ~ ^/rec(/|$) {"):]
    rec = rec[:rec.index("\n    }")]
    # Spec 047: Playdate sendet eine Aufnahme am Stück (bis 512 KB, CHUNK_MAX); der Rest bleibt bei 64 KB
    assert "client_max_body_size 512k;" in rec and "limit_req zone=pdc_geraete" in rec
    assert "proxy_pass http://127.0.0.1:8001;" in rec and "proxy_set_header X-PDC-Zone public;" in rec
    assert "limit_req zone=pdc_geraete" in loc and "proxy_pass http://127.0.0.1:8001;" in loc
    assert "client_max_body_size 64k;" in loc
    assert "proxy_set_header X-PDC-Zone public;" in loc
    assert "location ~ ^/(assets|geraet)(/|$) {\n        return 404;" in pub
    assert "location = /r1 {" in pub
    assert "limit_req" not in tail


def test_devices_public_netztest_probe(tmp_path, home):
    """Spec 048: Der Netztest des Playdate (PUT/GET /rec/probe, bis 512 KB) läuft durch dieselbe Location wie
    die Aufnahmen; keine eigene Location, die /rec/probe auf 64 KB begrenzen oder sperren würde."""
    import re as _re
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--devices-public", "1")) == 0
    _, pub = blocks(conf_of(tmp_path))
    locs = _re.findall(r"location (~|=|\^~)? ?(\S+) \{", pub)
    hits = []
    for kind, pat in locs:
        if kind == "~" and _re.match(pat, "/rec/probe"):
            hits.append(pat)
        elif kind == "=" and pat == "/rec/probe":
            hits.append(pat)
    assert hits and hits[0] == "^/rec(/|$)"
    rec = pub[pub.index("location ~ ^/rec(/|$) {"):]
    rec = rec[:rec.index("\n    }")]
    assert "client_max_body_size 512k;" in rec and "proxy_pass http://127.0.0.1:8001;" in rec
    assert "Netztest /rec/probe" in pub
    # Nachtrag: der Playdate hält die Verbindung bis 60 s und pingt alle 20 s; die Frontdoor hält sie länger
    m = _re.search(r"keepalive_timeout (\d+)s;", rec)
    assert m and int(m.group(1)) > 60 and fd.DEVICE_KEEPALIVE_S == int(m.group(1))
    small = pub[pub.index("location ~ ^/(r1|task-text"):]
    assert "keepalive_timeout" not in small[:small.index("\n    }")]


def test_devices_public_pairing(tmp_path, home):
    """Spec 037 (ADR 72): mit dem Schalter genau die zwei Kopplungs-Pfade, Start mit eigener Bremse."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--devices-public", "1")) == 0
    conf = conf_of(tmp_path)
    tail, pub = blocks(conf)
    assert "limit_req_zone $binary_remote_addr zone=pdc_kopplung:1m rate=6r/m;" in conf

    def loc(head):
        part = pub[pub.index(head):]
        return part[:part.index("\n    }")]

    start = loc("location = /geraet/v1/kopplung {")
    assert "limit_req zone=pdc_kopplung burst=3 nodelay;" in start
    assert "client_max_body_size 4k;" in start and "proxy_pass http://127.0.0.1:8001;" in start
    assert "proxy_set_header X-PDC-Zone public;" in start
    fetch = loc("location = /geraet/v1/kopplung/abholen {")
    assert "limit_req zone=pdc_geraete" in fetch and "client_max_body_size 4k;" in fetch
    # exakte Treffer stehen vor der Regex-Sperre für den Rest von /geraet/
    assert pub.index("location = /geraet/v1/kopplung {") < pub.index("location ~ ^/(assets|geraet)(/|$)")
    assert pub.count("location = /geraet/") == 3          # dazu der Bild-Abruf (Spec 039)
    assert "/geraet/v1/kopplung" not in tail   # Tailnet unverändert über die allgemeine Weiterleitung
    # ohne Schalter: keine Kopplung von außen, keine Bremse
    d2 = tmp_path / "aus"
    d2.mkdir()
    s2 = site(d2, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(d2, home, s2)) == 0
    conf2 = conf_of(d2)
    assert "kopplung" not in conf2 and "pdc_kopplung" not in conf2


def test_devices_public_picpak_pull(tmp_path, home):
    """Spec 039 (ADR 73): Bild-Abruf des Rahmens von außen nur mit dem Schalter, nur GET, eigene Bremse mit
    429 und Retry-After, vor der Sperre für den Rest von /geraet/."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--devices-public", "1")) == 0
    conf = conf_of(tmp_path)
    tail, pub = blocks(conf)
    assert "limit_req_zone $binary_remote_addr zone=pdc_picpak:1m rate=6r/m;" in conf

    def loc(head):
        part = pub[pub.index(head):]
        return part[:part.index("\n    }")]

    pull = loc("location = /geraet/v1/picpak/bild {")
    assert "limit_except GET { deny all; }" in pull
    assert "limit_req zone=pdc_picpak burst=3 nodelay;" in pull and "limit_req_status 429;" in pull
    assert "error_page 429 = @pdc_picpak_429;" in pull and "client_max_body_size 1k;" in pull
    assert "proxy_pass http://127.0.0.1:8001;" in pull and "proxy_set_header X-PDC-Zone public;" in pull
    limited = loc("location @pdc_picpak_429 {")
    assert 'add_header Retry-After "60" always;' in limited and "return 429" in limited and "rate_limited" in limited
    assert pub.index("location = /geraet/v1/picpak/bild {") < pub.index("location ~ ^/(assets|geraet)(/|$)")
    assert "picpak/bild" not in tail and "pdc_picpak" not in tail
    d2 = tmp_path / "aus"
    d2.mkdir()
    s2 = site(d2, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(d2, home, s2)) == 0
    conf2 = conf_of(d2)
    assert "picpak/bild" not in conf2 and "pdc_picpak" not in conf2


def test_devices_public_datenpakete(tmp_path, home):
    """Spec 054: Datenpakete von außen nur mit dem Schalter, nur GET/HEAD, Bremse der Geräte-API, als Präfix mit ^~
    (gewinnt gegen die Regex-Sperre für den Rest von /geraet/); im Tailnet über die allgemeine Weiterleitung."""
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--devices-public", "1")) == 0
    conf = conf_of(tmp_path)
    tail, pub = blocks(conf)

    def loc(head):
        part = pub[pub.index(head):]
        return part[:part.index("\n    }")]

    paket = loc("location ^~ /geraet/v1/paket/ {")
    assert "limit_except GET { deny all; }" in paket
    assert "limit_req zone=pdc_geraete burst=40 nodelay;" in paket and "limit_req_status 429;" in paket
    assert "client_max_body_size 1k;" in paket
    assert "proxy_pass http://127.0.0.1:8001;" in paket and "proxy_set_header X-PDC-Zone public;" in paket
    assert "/geraet/v1/paket" not in tail
    d2 = tmp_path / "aus"
    d2.mkdir()
    s2 = site(d2, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(d2, home, s2)) == 0
    assert "/geraet/v1/paket" not in conf_of(d2)


# ---------- Ablage für Dateien (Spec 058) ----------

def location(conf, head):
    i = conf.index(head)
    return conf[i:conf.index("\n    }", i)]


def test_files_upload_location_in_both_zones(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--files-max-mb", "200")) == 0
    for zone in blocks(conf_of(tmp_path)):
        loc = location(zone, "location = /concierge/dateien/api/hochladen {")
        for line in ("set $pdc_site concierge;", "auth_request /_pdc_auth;", "client_max_body_size 200m;",
                     "proxy_request_buffering off;", "proxy_send_timeout 3600s;", "proxy_read_timeout 3600s;",
                     "client_body_timeout 300s;", "limit_except PUT { deny all; }"):
            assert line in loc, line
        # Die übrige Web-UI behält die allgemeine Grenze (10m) und puffert wie bisher
        rest = location(zone, "location /concierge/ {")
        assert "client_max_body_size" not in rest and "proxy_request_buffering" not in rest
    tailnet, public = blocks(conf_of(tmp_path))
    assert tailnet.index("location = /concierge/dateien/api/hochladen") < tailnet.index("location /concierge/ {")
    for zone in (tailnet, public):   # die Prüf-Anfrage trägt die Content-Length der Hauptanfrage mit
        assert "client_max_body_size 200m;" in location(zone, "location = /_pdc_auth {")


def test_files_off_without_location(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    assert "dateien" not in conf_of(tmp_path) and "client_max_body_size" not in location(conf_of(tmp_path),
                                                                                         "location = /_pdc_auth {")
    assert fd.main(render_args(tmp_path, home, d, "--files-max-mb", "99999")) == 1


def test_files_shared_entry_lets_large_body_through(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--entrance", "shared", "--files-max-mb", "150")) == 0
    conf = conf_of(tmp_path)
    entry = conf[conf.index("# Gemeinsamer Eingang"):conf.index("# Zone tailnet")]
    assert "client_max_body_size 150m;" in entry and "proxy_request_buffering off;" in entry
    assert conf.count("location = /concierge/dateien/api/hochladen") == 2


# ---------- Tailnet-Tür am Unix-Socket (Spec 065) ----------

TSOCK = "/run/pocket-frontdoor/tailscale.sock"
SSOCK = "/run/pocket-server/frontdoor.sock"


def test_tailnet_socket_off_by_default(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d)) == 0
    conf = conf_of(tmp_path)
    assert fd.SOCKET_MARK not in conf and "listen 127.0.0.1:8080;" in conf
    assert fd.SERVER_UPSTREAM not in conf and "proxy_pass http://127.0.0.1:8000;" in conf
    tailnet, public = blocks(conf)
    assert "set $pdc_host $http_host;" in tailnet and "x_forwarded_host" not in conf


def test_tailnet_socket_separate(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--tailnet-socket", TSOCK, "--server-socket", SSOCK,
                               "--broker-socket", "/run/b/web.sock")) == 0
    conf = conf_of(tmp_path)
    assert conf.splitlines()[0] == fd.SOCKET_MARK
    tailnet, public = blocks(conf)
    # Tailnet nur am Socket, kein TCP-Port 8080 mehr; öffentlicher Eingang bleibt an 8081
    assert f"listen unix:{TSOCK};" in tailnet and "127.0.0.1:8080" not in conf
    assert "listen 127.0.0.1:8081;" in public
    # Host aus X-Forwarded-Host (tailscaled schickt an Unix-Ziele Host: localhost), Funnel nie als Tailnet
    assert "if ($http_x_forwarded_host) { set $pdc_host $http_x_forwarded_host; }" in tailnet
    assert "if ($http_tailscale_funnel_request) { return 404; }" in tailnet
    assert "proxy_set_header Host $pdc_host;" in tailnet
    # pocket-server: Tailnet über den Unix-Socket, öffentlich weiter über TCP 8001
    assert f"upstream {fd.SERVER_UPSTREAM} {{ server unix:{SSOCK}; keepalive 8; }}" in conf
    assert f"proxy_pass http://{fd.SERVER_UPSTREAM}/auth/check;" in tailnet
    assert f"proxy_pass http://{fd.SERVER_UPSTREAM};" in tailnet and "127.0.0.1:8000" not in conf
    assert "proxy_pass http://127.0.0.1:8001;" in public and fd.SERVER_UPSTREAM not in public
    # öffentlich: alle Tailscale-Kopfzeilen leer, auch App-Capabilities
    for h in fd.TS_HEADERS:
        assert f'proxy_set_header {h} "";' in public
    assert "x_forwarded_host" not in public


def test_tailnet_socket_shared(tmp_path, home):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--entrance", "shared", "--tailnet-socket", TSOCK,
                               "--server-socket", SSOCK)) == 0
    conf = conf_of(tmp_path)
    lines = conf.splitlines()
    assert fd.SOCKET_MARK in lines[:2] and fd.SHARED_MARK in lines[:2]
    entry = conf[conf.index("# Gemeinsamer Eingang"):conf.index("# Zone tailnet")]
    tailnet, public = blocks(conf)
    assert f"listen unix:{TSOCK};" in entry and "listen 127.0.0.1" not in conf
    assert "if ($http_x_forwarded_host) { set $pdc_host $http_x_forwarded_host; }" in entry
    assert "proxy_set_header Host $pdc_host;" in entry
    assert '"~^\\|.+" tailnet;' in entry and "default public;" in entry   # Funnel-Kennung → öffentlich, wie bisher
    assert f"proxy_pass http://{fd.SERVER_UPSTREAM};" in tailnet and "proxy_pass http://127.0.0.1:8001;" in public


@pytest.mark.parametrize("bad", ["relativ.sock", "/run/x y.sock", "/run/x;y"])
def test_tailnet_socket_path_checked(tmp_path, home, bad):
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    assert fd.main(render_args(tmp_path, home, d, "--tailnet-socket", bad)) == 1
    assert fd.main(render_args(tmp_path, home, d, "--server-socket", bad)) == 1


@pytest.mark.parametrize("entrance", ["separate", "shared"])
def test_tailnet_socket_nginx_accepts_config(tmp_path, home, entrance):
    import tempfile
    nginx = os.environ.get("FRONTDOOR_NGINX") or shutil.which("nginx")
    if not nginx:
        pytest.skip("nginx fehlt")
    mime = os.environ.get("MIME_TYPES", "/etc/nginx/mime.types")
    d = site(tmp_path, "app", static("app", home / "rolle/app/dist"))
    rt = tempfile.mkdtemp(prefix="fd-")
    args = render_args(tmp_path, home, d, "--mime-types", mime, "--entrance", entrance, "--files-max-mb", "200",
                       "--tailnet-socket", f"{rt}/tailscale.sock", "--server-socket", f"{rt}/server.sock",
                       "--broker-socket", "/run/pocket-broker/web.sock", "--karten-socket", "/run/k/web.sock",
                       "--eingang-socket", "/run/e/web.sock")
    args[args.index("--runtime-dir") + 1] = rt
    assert fd.main(args) == 0
    env = {k: v for k, v in os.environ.items() if k != "NGINX"}
    r = subprocess.run([nginx, "-e", "stderr", "-t", "-c", str(tmp_path / "out" / "nginx.conf")],
                       capture_output=True, text=True, env=env)
    shutil.rmtree(rt, ignore_errors=True)
    assert r.returncode == 0, r.stderr
