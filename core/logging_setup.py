from __future__ import annotations
import logging
import re
import pathlib
from logging.handlers import RotatingFileHandler

_SECRET_KEYS = (r"(?:access_token|refresh_token|id_token|client_secret|secret|authorization|token"
                r"|password|passwd|pass|pwd|api[_-]?key)")
# key, then its value: a quoted string (spaces included), an authorization
# scheme and its credential, or everything up to the next separator.
_KV = re.compile(
    rf'(?i)(?<![A-Za-z0-9])({_SECRET_KEYS}["\']?\s*[:=]\s*)'
    r'((?:bearer|basic)\s+[^\s"\',}]+|"[^"]*"|\'[^\']*\'|[^\s"\',}]+)')
_LONGB64 = re.compile(r'\b[A-Za-z0-9_\-]{40,}\b')
_REDACTED = "***REDACTED***"


def redact(msg: str) -> str:
    msg = _KV.sub(lambda m: m.group(1) + _REDACTED, msg)
    return _LONGB64.sub(_REDACTED, msg)


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True


def _redact_every_logger() -> None:
    """Every record of the process is redacted when it is created, whatever the
    logger that emits it (uvicorn, the Google libraries) and its handlers: the
    handlers of the "maily" logger alone would not see them."""
    factory = logging.getLogRecordFactory()
    if getattr(factory, "_maily_redacts", False):
        return

    def make_record(*args, **kwargs):
        record = factory(*args, **kwargs)
        record.msg = redact(record.getMessage())
        record.args = None
        return record

    make_record._maily_redacts = True
    logging.setLogRecordFactory(make_record)


def configure_logging(logs_dir, level: str = "INFO") -> logging.Logger:
    _redact_every_logger()
    logs_dir = pathlib.Path(logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("maily")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    redaction = RedactionFilter()
    fileh = RotatingFileHandler(logs_dir / "maily.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    streamh = logging.StreamHandler()
    for h in (fileh, streamh):
        h.setFormatter(fmt)
        h.addFilter(redaction)
        logger.addHandler(h)
    logger.propagate = False
    return logger
