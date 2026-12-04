import logging
from core.logging_setup import RedactionFilter, configure_logging


def _apply(msg):
    f = RedactionFilter()
    rec = logging.LogRecord("maily", logging.INFO, __file__, 1, msg, None, None)
    f.filter(rec)
    return rec.getMessage()


def test_redacts_token_kv():
    assert "REDACTED" in _apply('refresh_token=1//0abcDEFghiJKL')
    assert "1//0abcDEFghiJKL" not in _apply('refresh_token=1//0abcDEFghiJKL')


def test_redacts_json_secret():
    out = _apply('{"client_secret": "GOCSPX-supersecretvalue12345"}')
    assert "GOCSPX-supersecretvalue12345" not in out


def test_redacts_a_quoted_value_with_spaces():
    out = _apply('password="correct horse battery staple" user=me')
    assert "horse" not in out and "staple" not in out and "user=me" in out


def test_redacts_the_whole_authorization_header():
    out = _apply("Authorization: Bearer abc.def.ghi next=1")
    assert "abc.def.ghi" not in out and "next=1" in out


def test_redacts_pass_pwd_and_secret_keys():
    for text in ("pass=hunter2", "pwd: hunter2", "secret='hunter2'", '{"passwd": "hunter2"}'):
        assert "hunter2" not in _apply(text)


def test_a_key_inside_a_word_is_not_a_secret():
    assert _apply("compass=north") == "compass=north"


def test_redacts_the_records_of_other_loggers(tmp_path):
    configure_logging(tmp_path, level="INFO")
    other = logging.getLogger("uvicorn.test")
    seen = []

    class Grab(logging.Handler):
        def emit(self, record):
            seen.append(record.getMessage())

    other.addHandler(Grab())
    other.warning("token=abcdef123456 password=hunter2")
    assert seen and "hunter2" not in seen[0] and "abcdef123456" not in seen[0]


def test_keeps_normal_text():
    assert _apply("sync ok for account 3") == "sync ok for account 3"


def test_configure_writes_file(tmp_path):
    logger = configure_logging(tmp_path, level="INFO")
    logger.info("refresh_token=1//0secretTOKENvalue999")
    for h in logger.handlers:
        h.flush()
    content = (tmp_path / "maily.log").read_text()
    assert "1//0secretTOKENvalue999" not in content
    assert "REDACTED" in content


def test_a_badly_formed_log_call_does_not_raise_and_is_still_redacted(tmp_path):
    configure_logging(tmp_path, level="INFO")
    log = logging.getLogger("maily.test")
    log.info("two placeholders %s %s password=hunter2", "one")          # TypeError in getMessage
    log.info("no placeholder token=abcdef123456", "extra argument")       # TypeError too
    for h in logging.getLogger("maily").handlers:
        h.flush()
    content = (tmp_path / "maily.log").read_text()
    assert "hunter2" not in content and "abcdef123456" not in content
    assert "two placeholders" in content


def test_an_unclosed_quote_is_redacted_like_before():
    for text in ('password="hunter2', "token='hunter2 next=1", 'secret="hunter2'):
        assert "hunter2" not in _apply(text)
    assert "next=1" in _apply("token='hunter2 next=1")
