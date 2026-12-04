import os, stat
import pytest
from core import runtime


@pytest.fixture(autouse=True)
def tmp_secret_store(monkeypatch, tmp_path):
    from core import secret_file
    monkeypatch.setattr(secret_file.paths, "runtime_dir", lambda override=None: tmp_path)
    return tmp_path


def test_token_is_new_at_each_launch_and_not_stored():
    from core import secret_file
    t1, t2 = runtime.new_api_token(), runtime.new_api_token()
    assert t1 != t2 and len(t1) >= 20
    assert secret_file.get("api_token") is None


def test_old_stored_token_is_removed():
    from core import secret_file
    secret_file.set("api_token", "old")
    secret_file.set("other", "keep")
    runtime.new_api_token()
    assert secret_file.get("api_token") is None and secret_file.get("other") == "keep"


def test_runtime_file_roundtrip(tmp_path):
    p = tmp_path / "runtime.json"
    out = runtime.write_runtime_file(p, "127.0.0.1", 54321)
    assert out["port"] == 54321
    assert out["base_url"] == "http://127.0.0.1:54321"
    data = runtime.read_runtime_file(p)
    assert data["base_url"] == "http://127.0.0.1:54321"
    assert "token" not in data
    if os.name == "posix":
        assert stat.S_IMODE(p.stat().st_mode) == 0o600


def test_runtime_file_carries_the_token_with_0600(tmp_path):
    p = tmp_path / "runtime.json"
    data = runtime.write_runtime_file(p, "127.0.0.1", 50123, token="abc")
    assert data["token"] == "abc"
    loaded = runtime.read_runtime_file(p)
    assert loaded["token"] == "abc" and loaded["port"] == 50123 and loaded["host"] == "127.0.0.1"
    if os.name == "posix":
        assert stat.S_IMODE(p.stat().st_mode) == 0o600


class _FakeOs:
    """`os` as seen by core.runtime on Windows: name is "nt" and fchmod is absent
    (patching the real os.name would break pathlib)."""

    name = "nt"

    def __getattr__(self, attr):
        if attr == "fchmod":
            raise AttributeError("fchmod")
        return getattr(os, attr)


def test_runtime_file_without_fchmod_non_posix(tmp_path, monkeypatch):
    # On Windows os.fchmod does not exist (Python < 3.13): the file must still be written.
    p = tmp_path / "runtime.json"
    monkeypatch.setattr(runtime, "os", _FakeOs())
    data = runtime.write_runtime_file(p, "127.0.0.1", 50123, token="abc")
    assert data["token"] == "abc"
    assert runtime.read_runtime_file(p)["token"] == "abc"


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_runtime_file_calls_fchmod_0600_on_posix(tmp_path, monkeypatch):
    p = tmp_path / "runtime.json"
    calls = []
    real = os.fchmod
    monkeypatch.setattr(os, "fchmod", lambda fd, mode: (calls.append(mode), real(fd, mode))[1])
    runtime.write_runtime_file(p, "127.0.0.1", 50123, token="abc")
    assert calls == [0o600]


def test_runtime_file_fixes_loose_permissions(tmp_path):
    # Pre-create file with loose permissions (simulates old Maily runtime.json).
    p = tmp_path / "runtime.json"
    p.write_text('{"old": "data"}')
    os.chmod(p, 0o644)
    assert stat.S_IMODE(p.stat().st_mode) == 0o644
    # write_runtime_file should fix permissions before writing token.
    data = runtime.write_runtime_file(p, "127.0.0.1", 50123, token="xyz")
    assert data["token"] == "xyz"
    # Verify permissions are fixed to 0o600.
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    loaded = runtime.read_runtime_file(p)
    assert loaded["token"] == "xyz"


@pytest.mark.skipif(os.name != "posix", reason="fchmod is only called on POSIX")
def test_runtime_file_no_fd_leak_on_fchmod_error(tmp_path, monkeypatch):
    # Verify fd is closed if os.fchmod raises (fd leak protection).
    p = tmp_path / "runtime.json"
    fd_count_before = len(os.listdir("/dev/fd")) if os.path.exists("/dev/fd") else -1

    def raise_on_fchmod(fd, mode):
        raise OSError("test error from fchmod")

    monkeypatch.setattr("os.fchmod", raise_on_fchmod)
    with pytest.raises(OSError, match="test error from fchmod"):
        runtime.write_runtime_file(p, "127.0.0.1", 50123, token="abc")

    # Verify fd was closed (no leak): /dev/fd count should be same.
    if os.path.exists("/dev/fd"):
        fd_count_after = len(os.listdir("/dev/fd"))
        assert fd_count_after == fd_count_before, "fd leak detected"


def test_remove_runtime_file_only_removes_the_file_of_this_launch(tmp_path):
    p = tmp_path / "runtime.json"
    runtime.write_runtime_file(p, "127.0.0.1", 5000, token="mine")
    runtime.remove_runtime_file(p, "someone-else")
    assert p.exists()
    runtime.remove_runtime_file(p, "mine")
    assert not p.exists()
    runtime.remove_runtime_file(p, "mine")        # already gone: no error


def test_health_proof_depends_on_token_and_challenge():
    a = runtime.health_proof("t1", "c")
    assert a == runtime.health_proof("t1", "c")
    assert a != runtime.health_proof("t2", "c") and a != runtime.health_proof("t1", "d")
