from __future__ import annotations
import hashlib
import hmac
import json
import os
import pathlib
import secrets
from core import secret_file

SERVICE = "Maily"
_TOKEN_KEY = "api_token"
SCHEMA_VERSION = "1"


def new_api_token() -> str:
    """A fresh token for this launch. It lives in runtime.json only (0600);
    the one older versions kept in secrets.enc is removed. Raises
    SecretStoreError when the secret store is unreadable (nothing is changed)."""
    secret_file.delete(_TOKEN_KEY)
    return secrets.token_urlsafe(32)


def health_proof(token: str, challenge: str) -> str:
    """What /health answers to a challenge: only the process that holds the
    token of this launch can compute it, so a program that grabbed the port
    first cannot pass for the Maily server."""
    return hmac.new(token.encode(), challenge.encode(), hashlib.sha256).hexdigest()


def remove_runtime_file(path, token: str) -> None:
    """Deletes runtime.json when it is still the one of this launch (same
    token): a later launch's file is left alone."""
    path = pathlib.Path(path)
    try:
        data = read_runtime_file(path)
        if data and data.get("token") == token:
            path.unlink()
    except (OSError, ValueError):
        pass


def write_runtime_file(path, host: str, port: int, token: str | None = None) -> dict:
    path = pathlib.Path(path)
    data = {
        "host": host,
        "port": port,
        "base_url": f"http://{host}:{port}",
        "schema_version": SCHEMA_VERSION,
    }
    if token is not None:
        data["token"] = token
    # Create file with 0600 permissions atomically (never world-readable).
    # Fix permissions before writing any token bytes (handles pre-existing loose perms).
    # Close fd exactly once on all paths: exception handlers close it if setup fails.
    # os.fchmod only exists on POSIX (on Windows it appears in Python 3.13): same
    # guard as prefs.py and secret_file.py.
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        f = os.fdopen(fd, "w", encoding="utf-8")
    except BaseException:
        os.close(fd)
        raise
    with f:
        json.dump(data, f, indent=2)
    return data


def read_runtime_file(path) -> dict | None:
    path = pathlib.Path(path)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
