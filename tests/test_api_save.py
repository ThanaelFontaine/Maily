"""The window saves files through the API (MAIL-25 lot 1b): POST .../save routes
that write in Downloads by core.filenames.save_from_mail, marked as coming from
the internet, and answer without any path. Kept apart from test_api_v2.py."""
import ast
import pathlib

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from core import filenames, quarantine
from core.store import Store

TOKEN = "tok"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def _auth():
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    return h.resolve()


@pytest.fixture
def marks(monkeypatch):
    seen = []

    def fake(path, platform=None):
        seen.append((path, path.stat().st_size))
        return quarantine.APPLIED

    monkeypatch.setattr(quarantine, "mark_from_mail", fake)
    return seen


@pytest.fixture
def ids(database):
    store = Store(database)
    a = store.upsert_account("me@example.com")
    mid = store.upsert_message(a, "g1")
    store.replace_attachments(mid, [{"filename": "x", "mime_type": "application/pdf", "size": 1,
                                     "gmail_attachment_id": "att1", "content_id": None}])
    return store, mid, store.list_attachments(mid)[0]["id"]


def _client(store, **kw):
    kw.setdefault("download_fn", lambda m, a: (b"DATA", "application/pdf", "contrat.pdf"))
    kw.setdefault("eml_fn", lambda m: (b"From: a\r\n\r\nhi", "message.eml"))
    return TestClient(create_app(store, TOKEN, **kw))


def _routes(mid, att):
    return [f"/messages/{mid}/attachments/{att}/save", f"/messages/{mid}/eml/save"]


def _no_file(home):
    return not [p for p in home.rglob("*") if p.is_file()]


def test_routes_refuse_a_request_without_the_token(ids, home, marks):
    store, mid, att = ids
    c = _client(store)
    for url in _routes(mid, att):
        assert c.post(url).status_code == 401
        assert c.post(url, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert _no_file(home)


def test_routes_refuse_a_foreign_host(ids, home, marks):
    store, mid, att = ids
    c = _client(store)
    for url in _routes(mid, att):
        r = c.post(url, headers={**_auth(), "Host": "evil.example"})
        assert r.status_code == 403
    assert _no_file(home)


def test_routes_have_no_get_variant(ids):
    store, mid, att = ids
    c = _client(store)
    for url in _routes(mid, att):
        assert c.get(url, headers=_auth()).status_code in (404, 405)


def test_unknown_message_and_attachment_give_404(ids, home, marks):
    store, mid, att = ids
    c = _client(store)
    assert c.post("/messages/999/attachments/1/save", headers=_auth()).status_code == 404
    assert c.post("/messages/999/eml/save", headers=_auth()).status_code == 404
    assert c.post(f"/messages/{mid}/attachments/999/save", headers=_auth()).status_code == 404
    assert _no_file(home)


def test_not_wired_gives_501(ids, home):
    store, mid, att = ids
    c = TestClient(create_app(store, TOKEN))
    for url in _routes(mid, att):
        assert c.post(url, headers=_auth()).status_code == 501


def test_attachment_is_written_in_downloads_without_any_path(ids, home, marks):
    store, mid, att = ids
    r = _client(store).post(_routes(mid, att)[0], headers=_auth())
    assert r.status_code == 200
    assert r.json() == {"name": "contrat.pdf", "folder": "Downloads", "quarantine": "applied"}
    assert str(home) not in r.text
    assert (home / "Downloads" / "contrat.pdf").read_bytes() == b"DATA"
    assert marks == [(home / "Downloads" / "contrat.pdf", 0)]  # marked before the content


def test_eml_is_written_in_downloads(ids, home, marks):
    store, mid, att = ids
    r = _client(store).post(_routes(mid, att)[1], headers=_auth())
    assert r.status_code == 200
    assert r.json() == {"name": "message.eml", "folder": "Downloads", "quarantine": "applied"}
    assert (home / "Downloads" / "message.eml").read_bytes() == b"From: a\r\n\r\nhi"


def test_two_calls_write_two_files_the_second_numbered(ids, home, marks):
    store, mid, att = ids
    c = _client(store)
    first = c.post(_routes(mid, att)[0], headers=_auth()).json()
    second = c.post(_routes(mid, att)[0], headers=_auth()).json()
    assert first["name"] == "contrat.pdf" and second["name"] == "contrat (1).pdf"
    assert sorted(p.name for p in (home / "Downloads").iterdir()) == ["contrat (1).pdf", "contrat.pdf"]


def test_a_hostile_name_is_cleaned(ids, home, marks):
    store, mid, att = ids
    c = _client(store, download_fn=lambda m, a: (b"x", "", "../../etc/evil.txt"))
    r = c.post(_routes(mid, att)[0], headers=_auth())
    assert r.status_code == 200 and r.json()["name"] == "evil.txt"
    assert [p.name for p in home.rglob("*") if p.is_file()] == ["evil.txt"]


def test_quarantine_failure_saves_nothing(ids, home, monkeypatch):
    store, mid, att = ids

    def boom(path, platform=None):
        raise quarantine.QuarantineFailed("OSError", 13)

    monkeypatch.setattr(quarantine, "mark_from_mail", boom)
    c = _client(store)
    for url in _routes(mid, att):
        r = c.post(url, headers=_auth())
        assert r.status_code == 500
        assert r.headers["x-maily-error"] == "quarantine_failed"
        assert str(home) not in r.text
    assert _no_file(home)


def test_permission_error_gives_folder_access_denied(ids, home, monkeypatch):
    store, mid, att = ids
    secret = str(home / "Downloads" / "private")

    def denied(*a, **k):
        raise PermissionError(1, "Operation not permitted", secret)

    monkeypatch.setattr(filenames, "save_from_mail", denied)
    c = _client(store)
    for url in _routes(mid, att):
        r = c.post(url, headers=_auth())
        assert r.status_code == 403 and r.headers["x-maily-error"] == "folder_access_denied"
        assert "private" not in r.text


def test_other_oserror_gives_save_failed_without_path(ids, home, monkeypatch):
    store, mid, att = ids

    def full(*a, **k):
        raise OSError(28, "No space left on device", str(home / "Downloads" / "x"))

    monkeypatch.setattr(filenames, "save_from_mail", full)
    r = _client(store).post(_routes(mid, att)[0], headers=_auth())
    assert r.status_code == 500 and r.headers["x-maily-error"] == "save_failed"
    assert str(home) not in r.text and "space" not in r.text


def test_destination_refused_gives_dest_path_not_allowed(ids, home, monkeypatch):
    # The allowed roots are resolved like the folder, so a linked Downloads is
    # accepted; the refusal is simulated where the check lives.
    store, mid, att = ids

    def refused(*a, **k):
        raise filenames.DestinationNotAllowed("the folder must be inside Downloads")

    monkeypatch.setattr(filenames, "resolve_destination", refused)
    c = _client(store)
    for url in _routes(mid, att):
        r = c.post(url, headers=_auth())
        assert r.status_code == 403 and r.headers["x-maily-error"] == "dest_path_not_allowed"
    assert _no_file(home)


def test_fetch_failures_give_502_without_the_cause(ids, home, marks):
    store, mid, att = ids

    def boom(*a):
        raise RuntimeError("secret detail of the server")

    c = _client(store, download_fn=boom, eml_fn=boom)
    r1 = c.post(_routes(mid, att)[0], headers=_auth())
    r2 = c.post(_routes(mid, att)[1], headers=_auth())
    assert (r1.status_code, r1.headers["x-maily-error"]) == (502, "download_failed")
    assert (r2.status_code, r2.headers["x-maily-error"]) == (502, "eml_failed")
    assert "secret" not in r1.text + r2.text


# --- the web view's own download stays off ---------------------------------

def _is_key(n):
    return isinstance(n, ast.Constant) and n.value == "ALLOW_DOWNLOADS"


def _is_false(n):
    return isinstance(n, ast.Constant) and n.value is False


def _writes_allow_downloads(tree):
    """Lines where the code could turn ALLOW_DOWNLOADS on: settings["..."] = x,
    settings.update(...), settings.setdefault(...), a dict literal that holds
    the key set to something other than False. Comments are not in the tree."""
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Subscript) and _is_key(t.slice):
                    if not (isinstance(node, ast.Assign) and _is_false(node.value)):
                        hits.append(node.lineno)
                if isinstance(t, ast.Attribute) and t.attr == "ALLOW_DOWNLOADS":
                    hits.append(node.lineno)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("update", "setdefault"):
                parts = list(node.args) + [k.value for k in node.keywords]
                if any(_is_key(n) for p in parts for n in ast.walk(p)):
                    hits.append(node.lineno)
                if any(k.arg == "ALLOW_DOWNLOADS" for k in node.keywords):
                    hits.append(node.lineno)
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if k is not None and _is_key(k) and not _is_false(v):
                    hits.append(node.lineno)
    return hits


def test_the_checker_sees_every_way_to_turn_downloads_on():
    for src in ('webview.settings["ALLOW_DOWNLOADS"] = True',
                'webview.settings["ALLOW_DOWNLOADS"] = flag',
                'webview.settings.update({"ALLOW_DOWNLOADS": True})',
                'webview.settings.update(ALLOW_DOWNLOADS=True)',
                'webview.settings.setdefault("ALLOW_DOWNLOADS", True)',
                's = {"ALLOW_DOWNLOADS": True}'):
        assert _writes_allow_downloads(ast.parse(src)), src
    for src in ('# webview.settings["ALLOW_DOWNLOADS"] = True',
                'webview.settings["ALLOW_DOWNLOADS"] = False',
                'webview.settings["OTHER"] = True'):
        assert not _writes_allow_downloads(ast.parse(src)), src


def test_no_file_of_app_turns_allow_downloads_on():
    files = sorted((ROOT / "app").rglob("*.py"))
    assert files
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
        assert _writes_allow_downloads(tree) == [], f"{f.name} turns ALLOW_DOWNLOADS on"


def test_the_front_end_no_longer_builds_a_blob_download():
    js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "createObjectURL" not in js and "a.download" not in js
    assert "/attachments/${attId}/save" in js and "/eml/save" in js
