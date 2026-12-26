from __future__ import annotations
import re
import secrets
import pathlib
import urllib.parse
import webbrowser
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from core import runtime
from core.sanitize import sanitize_html_report

# Hosts accepted in the Host header (DNS rebinding protection).
# The tests add "testserver" (TestClient's default host) through
# tests/conftest.py; it is never accepted in production.
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
# Pages opened by POST /update/open. Fixed here, never taken from a request.
_DOWNLOAD_URLS = {
    "fr": "https://maily.thanaelfontaine.eu/fr/telecharger/",
    None: "https://maily.thanaelfontaine.eu/download/",
}
# Shape of the data: URI substituted for a cid: reference: raster image, base64 only.
_INLINE_URI = re.compile(r"data:image/(?:png|jpeg|gif|webp|bmp|avif);base64,[A-Za-z0-9+/]*={0,2}")
# Shape accepted for a Content-ID (RFC 5322 msg-id characters): never a quote, a
# bracket or a space.
_CONTENT_ID = re.compile(r"[A-Za-z0-9!#$%&*+./=?^_`{|}~@-]+")
# Characters of data: URI that the repeated uses of inline images may add to one
# HTML response. The first use of each Content-ID does not count.
_REPEATED_INLINE_URI_BUDGET = 16 * 1024 * 1024
_RELEASES_URL = "https://github.com/ThanaelFontaine/Maily/releases/latest"
_CATEGORY_LABELS = {
    "promotions": "CATEGORY_PROMOTIONS",
    "social": "CATEGORY_SOCIAL",
    "updates": "CATEGORY_UPDATES",
    "forums": "CATEGORY_FORUMS",
}


class SendPayload(BaseModel):
    account_id: int
    to: str
    subject: str = ""
    body_text: str = ""
    body_html: str | None = None
    cc: str | None = None
    in_reply_to: str | None = None
    thread_id: str | None = None
    attachments: list[dict] = []
    idempotency_key: str | None = None


class ModifyPayload(BaseModel):
    add_labels: list[str] = []
    remove_labels: list[str] = []


def _fail(status: int, code: str, detail: str) -> HTTPException:
    """HTTP error with an English `detail` and a stable code for the interface.

    The code travels in the X-Maily-Error header: the frontend translates it
    (frontend/i18n/*.json, keys "error.<code>"), so no text from the API is
    ever shown as is.
    """
    return HTTPException(status_code=status, detail=detail, headers={"X-Maily-Error": code})


class ImapConnectPayload(BaseModel):
    email: str
    password: str
    host: str = "imap.orange.fr"
    port: int = 993


# Content Security Policy of the main page (MAIL-21 point 3). No inline script and
# no inline event handler exist in the interface, so scripts come from the
# server only ('unsafe-eval' stays: pywebview's evaluate_js, which the window
# self-check of the CI relies on, wraps its code in eval). Inline styles stay (style attributes of the interface). Images:
# the reading frame is an iframe whose document inherits this policy, and its
# own policy (see buildDoc in app.js) already limits remote images to when the
# user allows them; the page therefore lets http(s) images through and the
# frame's policy narrows them again.
_PAGE_CSP = ("default-src 'none'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
             "img-src 'self' data: https: http:; connect-src 'self'; frame-src 'self' about:; "
             "object-src 'none'; base-uri 'none'; form-action 'none'")


def create_app(store, token, sync_fn=None, send_fn=None, act_fn=None,
               download_fn=None, inline_fn=None, labels_fn=None, frontend_dir=None,
               glass_fn=None, glass_get_fn=None, add_google_fn=None,
               logout_fn=None, eml_fn=None, add_imap_fn=None, offline=False) -> FastAPI:
    # offline=True (demo mode): the update check never touches the network.
    app = FastAPI(title="Maily API")

    def _host_ok(request: Request) -> bool:
        host = (request.headers.get("host") or "").split(":")[0]
        return host in _LOCAL_HOSTS

    async def guard(request: Request):
        if not _host_ok(request):
            raise _fail(403, "unauthorized", "host not allowed")
        auth = request.headers.get("authorization", "")
        if not secrets.compare_digest(auth.encode(), f"Bearer {token}".encode()):
            raise _fail(401, "unauthorized", "unauthorized")

    def rows(rs):
        return [dict(r) for r in rs]

    @app.get("/health")
    def health(request: Request):
        out = {"status": "ok"}
        # The launcher sends a random challenge; the answer proves that this is
        # the server of this launch (it needs the launch token).
        challenge = request.headers.get("x-maily-challenge")
        if challenge and len(challenge) <= 128:
            out["proof"] = runtime.health_proof(token, challenge)
        return out

    @app.get("/about", dependencies=[Depends(guard)])
    def about():
        import core
        from core import paths
        return {"version": core.__version__, "data_dir": str(paths.runtime_dir())}

    def _prefs_payload():
        from core import prefs
        return {"prefs": prefs.load(), "stored": sorted(prefs.stored_keys())}

    @app.get("/prefs", dependencies=[Depends(guard)])
    def prefs_get():
        # Interface preferences (theme, Classic mode, remote images, list
        # width, language), stored in prefs.json: the webview's localStorage
        # does not survive the port change from one launch to the next.
        return _prefs_payload()

    @app.post("/prefs", dependencies=[Depends(guard)])
    async def prefs_post(request: Request):
        from core import prefs
        try:
            body = await request.json()
        except ValueError:
            raise _fail(400, "invalid_request", "invalid JSON")
        try:
            prefs.update(body)
        except prefs.InvalidPref as e:
            raise _fail(400, "invalid_request", str(e))
        return _prefs_payload()

    @app.get("/update", dependencies=[Depends(guard)])
    def update_get():
        from core import updates
        return updates.check(offline=offline)

    @app.post("/update/check", dependencies=[Depends(guard)])
    def update_check():
        from core import updates
        return updates.check(force=True, offline=offline)

    @app.post("/update/open", dependencies=[Depends(guard)])
    def update_open():
        from core import prefs, updates
        if offline:
            raise _fail(403, "invalid_request", "updates are disabled")
        if updates.kind() == "app":
            url = _DOWNLOAD_URLS["fr" if prefs.load()["language"] == "fr" else None]
        else:
            url = _RELEASES_URL
        webbrowser.open(url)
        return {"ok": True}

    @app.get("/glass", dependencies=[Depends(guard)])
    def glass_get():
        a = glass_get_fn() if glass_get_fn else 0.6
        return {"alpha": max(0.0, min(1.0, float(a)))}

    @app.post("/glass", dependencies=[Depends(guard)])
    async def glass(request: Request):
        # Sets the frosted glass density (vibrancy) of the Glassmorphism theme, live.
        try:
            body = await request.json()
            a = float(body.get("alpha"))
        except (TypeError, ValueError, AttributeError):
            raise _fail(400, "invalid_request", "invalid alpha")
        a = max(0.0, min(1.0, a))
        if glass_fn:
            glass_fn(a)
        return {"alpha": a}

    @app.get("/accounts", dependencies=[Depends(guard)])
    def accounts():
        return rows(store.list_accounts())

    @app.post("/accounts/google", dependencies=[Depends(guard)])
    def add_google():
        if add_google_fn is None:
            raise _fail(501, "not_available", "add account not wired")
        from core.auth import ReauthRequired, AuthTimeout
        from core.accounts_service import AddAccountInProgress
        try:
            return add_google_fn()
        except ReauthRequired as e:
            raise _fail(400, "reauth_required", str(e))
        except AuthTimeout as e:
            raise _fail(408, "auth_timeout", str(e))
        except AddAccountInProgress as e:
            raise _fail(409, "add_in_progress", str(e))
        except Exception as e:
            raise _fail(502, "provider_error", f"adding the account failed: {e}")

    @app.patch("/accounts/{account_id}", dependencies=[Depends(guard)])
    async def patch_account(account_id: int, request: Request):
        try:
            body = await request.json()
        except ValueError:
            raise _fail(400, "invalid_request", "invalid JSON")
        if not isinstance(body, dict):
            raise _fail(400, "invalid_request", "a JSON object is expected")
        dn = body.get("display_name")
        color = body.get("color")
        if dn is not None and not isinstance(dn, str):
            raise _fail(400, "invalid_display_name", "invalid display_name")
        if color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", color or ""):
            raise _fail(400, "invalid_color", "invalid color")
        if store.get_account(account_id) is None:
            raise _fail(404, "account_not_found", "account not found")
        store.update_account(account_id, display_name=dn, color=color)
        return dict(store.get_account(account_id))

    @app.post("/accounts/imap", dependencies=[Depends(guard)])
    def add_imap(payload: ImapConnectPayload):
        if add_imap_fn is None:
            raise _fail(501, "not_available", "add imap not wired")
        from core.imap_client import ImapError, ImapCertificateError
        from core.accounts_service import AddAccountInProgress
        try:
            return add_imap_fn(payload.email, payload.password, payload.host, payload.port)
        except ImapCertificateError as e:
            raise _fail(400, "imap_certificate", f"IMAP server certificate not verified: {e}")
        except ImapError as e:
            raise _fail(400, "imap_login_failed", f"IMAP connection failed: {e}")
        except AddAccountInProgress as e:
            raise _fail(409, "add_in_progress", str(e))
        except Exception as e:
            raise _fail(502, "provider_error", f"adding the account failed: {e}")

    @app.delete("/accounts/{account_id}", dependencies=[Depends(guard)])
    def delete_account(account_id: int):
        if logout_fn is None:
            raise _fail(501, "not_available", "logout not wired")
        if store.get_account(account_id) is None:
            raise _fail(404, "account_not_found", "account not found")
        try:
            logout_fn(account_id)
        except Exception as e:
            raise _fail(502, "provider_error", f"disconnecting failed: {e}")
        return {"ok": True}

    @app.get("/accounts/{account_id}/labels", dependencies=[Depends(guard)])
    def labels(account_id: int):
        labs = store.list_labels(account_id)
        if not labs and labels_fn:
            try:
                labels_fn(account_id)
            except Exception:
                pass
            labs = store.list_labels(account_id)
        return rows(labs)

    @app.get("/messages", dependencies=[Depends(guard)])
    def messages(account_id: int | None = None, category: str | None = None,
                 label: str | None = None, archived: bool = False, trashed: bool = False,
                 limit: int = 100, offset: int = 0):
        require, exclude = [], []
        if trashed:
            pass
        elif label:
            require.append(label)
        elif archived:
            exclude.append("INBOX")
        elif category:
            require.append("INBOX")
            if category == "primary":
                exclude += list(_CATEGORY_LABELS.values())
            elif category in _CATEGORY_LABELS:
                require.append(_CATEGORY_LABELS[category])
        else:
            require.append("INBOX")
        return rows(store.list_messages(account_id, require_labels=require, exclude_labels=exclude,
                                        trashed=trashed, limit=limit, offset=offset))

    @app.get("/threads", dependencies=[Depends(guard)])
    def threads(account_id: int | None = None, limit: int = 50, offset: int = 0):
        return rows(store.list_threads(account_id, limit, offset))

    @app.get("/threads/{thread_id}", dependencies=[Depends(guard)])
    def thread(thread_id: str, account_id: int | None = None):
        return rows(store.get_thread_messages(thread_id, account_id))

    @app.get("/messages/{message_id}", dependencies=[Depends(guard)])
    def message(message_id: int):
        m = store.get_message(message_id)
        if not m:
            raise _fail(404, "message_not_found", "not found")
        return dict(m)

    @app.get("/messages/{message_id}/html", dependencies=[Depends(guard)])
    def message_html(message_id: int, allow_remote: bool = False):
        m = store.get_message(message_id)
        if not m:
            raise _fail(404, "message_not_found", "not found")
        atts_by_cid: dict[str, dict] = {}
        if inline_fn:
            for att in store.list_attachments(message_id):
                cid = att["content_id"]
                # A Content-ID comes from the mail headers: only the shape of a
                # msg-id is accepted (no quote, bracket or space), anything else
                # is ignored for the substitution (MAIL-35).
                if cid and _CONTENT_ID.fullmatch(cid):
                    atts_by_cid.setdefault(cid, att)

        resolved: dict[str, str | None] = {}
        repeat_budget = _REPEATED_INLINE_URI_BUDGET

        def resolve_cid(cid: str) -> str | None:
            nonlocal repeat_budget
            att = atts_by_cid.get(cid)
            if att is None:
                return None
            # One read per Content-ID, success or failure: a mail with a thousand
            # <img src="cid:a"> must not make a thousand reads (MAIL-40).
            if cid not in resolved:
                try:
                    uri = inline_fn(message_id, att["id"])
                except Exception:
                    uri = None
                resolved[cid] = uri if uri and _INLINE_URI.fullmatch(uri) else None
                return resolved[cid]
            # Each repetition copies the whole URI into the response: past the
            # budget, the cid: reference stays as it is (MAIL-40).
            uri = resolved[cid]
            if uri is None or len(uri) > repeat_budget:
                return None
            repeat_budget -= len(uri)
            return uri

        html, blocked = sanitize_html_report(m["body_html"] or "", allow_remote=allow_remote,
                                             resolve_cid=resolve_cid if atts_by_cid else None)
        # Number of remote resources removed (tracking pixels, web images): the
        # interface uses it to offer "Show images".
        return HTMLResponse(html, headers={"X-Maily-Blocked-Remote": str(blocked)})

    @app.get("/messages/{message_id}/eml", dependencies=[Depends(guard)])
    def message_eml(message_id: int):
        if eml_fn is None:
            raise _fail(501, "not_available", "eml export not wired")
        if store.get_message(message_id) is None:
            raise _fail(404, "message_not_found", "not found")
        try:
            data, filename = eml_fn(message_id)
        except Exception as e:
            raise _fail(502, "eml_failed", f".eml export failed: {e}")
        fname = filename or f"message-{message_id}.eml"
        ascii_fallback = re.sub(r'[\r\n"]', "", fname.encode("ascii", "ignore").decode("ascii")) or "message.eml"
        utf8_star = urllib.parse.quote(fname, safe="")
        cd = f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_star}"
        return Response(content=data, media_type="message/rfc822",
                        headers={"Content-Disposition": cd})

    @app.get("/messages/{message_id}/attachments", dependencies=[Depends(guard)])
    def attachments(message_id: int):
        return rows(store.list_attachments(message_id))

    @app.get("/messages/{message_id}/attachments/{att_id}/download", dependencies=[Depends(guard)])
    def download_att(message_id: int, att_id: int):
        if download_fn is None:
            raise _fail(501, "not_available", "download not wired")
        try:
            data, mime, filename = download_fn(message_id, att_id)
        except Exception as e:
            raise _fail(502, "download_failed", f"download failed: {e}")
        fname = filename or "attachment"
        ascii_fallback = re.sub(r'[\r\n"]', "", fname.encode("ascii", "ignore").decode("ascii")) or "attachment"
        utf8_star = urllib.parse.quote(fname, safe="")
        cd = f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_star}"
        return Response(content=data, media_type="application/octet-stream",
                        headers={"Content-Disposition": cd})

    def _save_from_mail(data: bytes, filename: str) -> dict:
        """Writes a file that comes from a mail in the Downloads folder, by the
        one writing point that marks it as coming from the internet. The window
        saves files here: the web view's own download is off. The answer and the
        errors carry no path (the name and the folder come from the disk and the
        mail)."""
        from core import filenames, quarantine
        try:
            path, status = filenames.save_from_mail(None, filename, data)
        except filenames.DestinationNotAllowed:
            raise _fail(403, "dest_path_not_allowed", "the Downloads folder is not allowed")
        except quarantine.QuarantineFailed:
            raise _fail(500, "quarantine_failed",
                        "the file could not be marked as coming from the internet, "
                        "so it was not saved")
        except PermissionError:
            raise _fail(403, "folder_access_denied", "access to the folder was refused")
        except OSError:
            raise _fail(500, "save_failed", "could not save the file")
        return {"name": path.name, "folder": path.parent.name, "quarantine": status}

    @app.post("/messages/{message_id}/attachments/{att_id}/save", dependencies=[Depends(guard)])
    def save_att(message_id: int, att_id: int):
        if download_fn is None:
            raise _fail(501, "not_available", "download not wired")
        if store.get_message(message_id) is None:
            raise _fail(404, "message_not_found", "not found")
        if not any(a["id"] == att_id for a in store.list_attachments(message_id)):
            raise _fail(404, "attachment_not_found", "not found")
        try:
            data, _mime, filename = download_fn(message_id, att_id)
        except Exception:
            raise _fail(502, "download_failed", "download failed")
        return _save_from_mail(data, filename or "attachment")

    @app.post("/messages/{message_id}/eml/save", dependencies=[Depends(guard)])
    def save_eml(message_id: int):
        if eml_fn is None:
            raise _fail(501, "not_available", "eml export not wired")
        if store.get_message(message_id) is None:
            raise _fail(404, "message_not_found", "not found")
        try:
            data, filename = eml_fn(message_id)
        except Exception:
            raise _fail(502, "eml_failed", ".eml export failed")
        return _save_from_mail(data, filename or f"message-{message_id}.eml")

    @app.get("/search", dependencies=[Depends(guard)])
    def search(q: str, account_id: int | None = None, limit: int = 50):
        return rows(store.search_messages(q, account_id=account_id, limit=limit))

    @app.post("/accounts/{account_id}/sync", dependencies=[Depends(guard)])
    def sync(account_id: int):
        if sync_fn is None:
            raise _fail(501, "not_available", "sync not wired")
        return {"changed": sync_fn(account_id)}

    @app.post("/send", dependencies=[Depends(guard)])
    def send_endpoint(payload: SendPayload):
        if send_fn is None:
            raise _fail(501, "not_available", "send not wired")
        try:
            return send_fn(payload.model_dump())
        except Exception as e:
            raise _fail(502, "provider_error", f"sending failed: {e}")

    def _act(message_id, action, add=None, remove=None):
        if act_fn is None:
            raise _fail(501, "not_available", "actions not wired")
        from core.imap_client import NoTrashFolder
        try:
            return act_fn(message_id, action, add, remove)
        except NoTrashFolder as e:
            # Nothing was changed: the account has nowhere to put the message.
            raise _fail(409, "no_trash_folder", str(e))
        except Exception as e:
            raise _fail(502, "provider_error", f"action failed: {e}")

    @app.post("/messages/{message_id}/modify", dependencies=[Depends(guard)])
    def modify_msg(message_id: int, payload: ModifyPayload):
        return _act(message_id, "modify", payload.add_labels, payload.remove_labels)

    @app.post("/messages/{message_id}/trash", dependencies=[Depends(guard)])
    def trash_msg(message_id: int):
        return _act(message_id, "trash")

    @app.post("/messages/{message_id}/untrash", dependencies=[Depends(guard)])
    def untrash_msg(message_id: int):
        return _act(message_id, "untrash")

    if frontend_dir:
        fd = pathlib.Path(frontend_dir)
        app.mount("/static", StaticFiles(directory=str(fd)), name="static")

        @app.get("/", response_class=HTMLResponse)
        def index(request: Request):
            if not _host_ok(request):
                raise _fail(403, "unauthorized", "host not allowed")
            # The token is never served: the app hands it to its own window
            # in the launch address (see app/bootstrap.py).
            return HTMLResponse((fd / "index.html").read_text(encoding="utf-8"),
                                headers={"Content-Security-Policy": _PAGE_CSP})

    return app
