from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from app.core.config import LOGS_DIR

SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(sk-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(sk-ant-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(freellmapi-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(apik_[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z\-_\.]{16,})", re.IGNORECASE),
    re.compile(r"(ya29\.[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(1//[0-9A-Za-z\-_]{20,})"),
    re.compile(r'("refresh_token"\s*:\s*")([^"]+)(")'),
    re.compile(r'("access_token"\s*:\s*")([^"]+)(")'),
    re.compile(r'("client_secret"\s*:\s*")([^"]+)(")'),
]


def redact_secrets(text: str) -> str:
    if not text:
        return text
    masked = text
    for pattern in SECRET_PATTERNS:
        if pattern.groups == 3:
            masked = pattern.sub(r"\1***REDACTED***\3", masked)
        else:
            masked = pattern.sub("***REDACTED***", masked)
    return masked


class SecretRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("studio")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = SecretRedactingFilter()

    file_handler = RotatingFileHandler(
        LOGS_DIR / "studio.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    file_handler.addFilter(redactor)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    stream_handler.addFilter(redactor)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger
